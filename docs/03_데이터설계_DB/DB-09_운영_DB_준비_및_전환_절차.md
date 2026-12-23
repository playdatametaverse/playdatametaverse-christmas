# DB-09 운영 DB 준비 및 전환 절차

작성: 이여찬 (2026.12.23)

기준 문서: DB-05 테이블 정의서 7장, DB-07 데이터 무결성 및 트랜잭션 설계서, `infra/ansible/README.md`

- 행사 전 운영 DB를 만들고, 행사 중 필요하면 운영 모드를 바꾸는 순서를 한 곳에 모은 실행 절차
- 각 단계의 SQL 원문과 설계 근거는 DB-05 7.3–7.6에 있음. 이 문서는 실행 순서와 실제 서버 이름만 적음
- 실제 비밀번호와 서버 주소는 이 문서와 저장소에 적지 않음

## 1. 역할 분담

| 담당 | 하는 일 |
|---|---|
| DB 담당 | DB·계정 생성, 마이그레이션, 덤프·복원, 권한 부여, 운영 모드 전환, 행사 뒤 정리 |
| 인프라 담당 | 앱 서버 설치, PgBouncer 설치와 설정, 방화벽, 앱 환경 파일에 접속값 넣기 (`infra/ansible`) |
| 개발팀 | 배포할 코드 버전(`release.sha`) 확정 |

- DB 담당이 인프라 담당에게 넘기는 값: 앱 DB 이름, 앱 계정 이름, 앱 계정 비밀번호, 조정 서버 접속 포트
- 비밀번호는 메신저·이슈·문서에 남기지 않고 인프라 담당의 비밀값 보관 파일(`vault.local.yml`)에 직접 넣는 방식으로 전달

## 2. 서버와 계정

서버 (`infra/ansible/inventory.example.yml` 기준 이름)

| 서버 | DB 역할 | 쓰는 모드 |
|---|---|---|
| game01 | PostgreSQL 16 조정 서버. 미니게임 서버와 같은 기계 | ①②③ |
| worker01, worker02 | PostgreSQL 16 데이터 서버 | ③만 |
| service01, movement01, movement02 | 앱 서버. 각 서버의 PgBouncer(`127.0.0.1:16432`)를 거쳐 game01에 접속 | |

계정 (DB-05 7.3)

| 계정 | 예시 이름 | 권한 | 쓰는 곳 |
|---|---|---|---|
| 관리 계정 | `christmas_owner` | 앱 DB 소유자. 테이블 생성·변경, 마이그레이션, 권한 부여 | DB 담당이 game01에 직접 접속할 때만. 앱 환경 파일에 넣지 않음 |
| 앱 계정 | `christmas_app` | 테이블 조회·추가·수정·삭제, 시퀀스 사용. 테이블 생성·삭제 권한 없음 | 앱 환경 파일(`POSTGRES_USER`)과 PgBouncer |
| 슈퍼유저 | 서버 기존 계정 | 계정·DB 생성과 삭제, Citus 확장 생성, 데이터 서버 등록 | 3장 2·4단계와 ②③ 전환 |

- 이름은 예시. DB·계정 이름은 영문자나 밑줄로 시작하고 영숫자·밑줄만 씀 (`infra/ansible` 검사 규칙)
- 통계 계정(DB-05 7.3 ③)은 이번 행사에서 만들지 않음. 집계 쿼리는 관리 계정으로 실행함

비밀번호 다루기

- 계정은 비밀번호 없이 만든 뒤 `psql`의 `\password <계정>`으로 설정함. SQL 문장에 비밀번호를 쓰면 명령 이력과 서버 로그에 남을 수 있음
- `psql`, `pg_dump`, `pg_restore`, `manage.py`는 DB 담당 PC의 비밀번호 파일(`~/.pgpass`, 권한 600)이나 대화형 입력으로 접속함. 명령줄에 비밀번호를 쓰지 않음
- `manage.py`는 `POSTGRES_PASSWORD` 환경 변수가 필요하므로, 셸 이력에 남지 않게 `read -s POSTGRES_PASSWORD; export POSTGRES_PASSWORD`로 넣음

## 3. 행사 전 준비 (① 일반 단일 서버로 시작)

순서대로 실행. 모두 game01에 직접 접속함 (PgBouncer를 거치지 않음). `psql`은 `-v ON_ERROR_STOP=1`로 실행해 오류가 나면 멈추게 함.

1. 서버 확인
   - `SELECT version();`이 PostgreSQL 16
   - 운영 모드 ②③으로 갈 가능성이 있으면 `SELECT name, default_version FROM pg_available_extensions WHERE name = 'citus';`로 Citus 12.1 설치 여부 확인
   - 배포 코드의 마이그레이션이 확장(`btree_gist` 등)을 쓰는지 확인. 현재 dev 마이그레이션은 확장을 쓰지 않음. ①에서는 확장을 만들지 않음
2. 계정과 작업용 DB 만들기 (슈퍼유저, `postgres` DB에 접속)

```sql
CREATE ROLE christmas_owner LOGIN;
CREATE ROLE christmas_app LOGIN;
\password christmas_owner
\password christmas_app
CREATE DATABASE christmas_build OWNER christmas_owner ENCODING 'UTF8' TEMPLATE template0;
```

3. 마이그레이션 (관리 계정)
   - 코드 버전은 배포할 `release.sha`와 같아야 함
   - 그 버전의 `backend`에서 접속값을 관리 계정과 `christmas_build`로 주고 실행
   - `POSTGRES_HOST=<game01> POSTGRES_PORT=<포트> POSTGRES_DB=christmas_build POSTGRES_USER=christmas_owner python manage.py migrate --noinput` (`POSTGRES_PASSWORD`는 2장 방법으로 미리 넣음)
   - 시즌 행(christmas 0003·0004), 참가 기수와 테스트 기수(eventing 0014)가 이때 들어감
4. 덤프·복원으로 운영 DB 만들기
   - `migrate`만 한 DB는 나중에 Citus로 바꿀 때 실패함 (DB-05 7.4 3단계). 행사 중에는 할 수 없으므로 지금 함
   - `pg_dump -Fc -h <game01> -p <포트> -U christmas_owner -d christmas_build -f christmas_build.dump` 뒤 `chmod 600 christmas_build.dump`
   - 슈퍼유저, `postgres` DB에서: `CREATE DATABASE christmas OWNER christmas_owner ENCODING 'UTF8' TEMPLATE template0;`
   - `pg_restore -h <game01> -p <포트> -U christmas_owner -d christmas --no-owner --single-transaction christmas_build.dump`
   - 확인: 운영 DB에서 `SELECT count(*) FROM pg_attribute WHERE attrelid = 'accounts_profile'::regclass AND attisdropped;`가 0
   - 확인 뒤 슈퍼유저, `postgres` DB에서: `DROP DATABASE christmas_build;`. 덤프 파일은 바로 삭제
5. 앱 계정 권한 (관리 계정, 운영 DB `christmas`)

```sql
REVOKE ALL ON DATABASE christmas FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE christmas TO christmas_app;
GRANT USAGE ON SCHEMA public TO christmas_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO christmas_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO christmas_app;
ALTER DEFAULT PRIVILEGES FOR ROLE christmas_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO christmas_app;
ALTER DEFAULT PRIVILEGES FOR ROLE christmas_owner IN SCHEMA public
  GRANT USAGE ON SEQUENCES TO christmas_app;
```

   - 기본 권한 문장 때문에 이후 마이그레이션이 만드는 테이블에도 앱 권한이 자동으로 붙음. 마이그레이션은 반드시 관리 계정으로 실행
6. 확인 (관리 계정, 운영 DB `christmas`)
   - `python manage.py showmigrations`에 적용 안 된 항목 없음 (접속값은 3단계와 같되 DB만 `christmas`)
   - 먼저 `SET TIME ZONE 'Asia/Seoul';`
   - 시즌 행: `SELECT event_uuid FROM event_definition;`에 `81205387-1315-5ef5-a0e0-349cdd5fb5cf` 1행
   - 본 운영 회차: `SELECT phase, starts_at, ends_at FROM event_open_window;`가 `MAIN` 1행, 2026-12-24 09:50–18:00
   - 가입 기수: `SELECT code FROM eventing_classgroup ORDER BY code;`에 학생 기수 6개, `unassigned`, `test-account`
   - 앱 계정 권한: 앱 계정으로 접속해 `SELECT count(*) FROM auth_user;` 성공, `SELECT has_schema_privilege('public', 'CREATE');`가 false
7. 접속 경로 확인 (인프라 담당과 함께)
   - game01의 `listen_addresses`, 접속 허용 목록(`pg_hba.conf`), 방화벽이 앱 서버 3대의 앱 계정 접속과 DB 담당의 직접 접속을 받음
   - 앱 계정 접속 방식은 비밀번호 인증(`scram-sha-256`). 인프라의 PgBouncer가 같은 방식으로 인증함
8. 인프라 담당에게 전달
   - 앱 DB 이름 `christmas`, 앱 계정 `christmas_app`, 비밀번호, game01 포트
   - 인프라 담당이 `infra/ansible`을 실행하면 각 앱 서버에서 PgBouncer를 거친 `SELECT 1`까지 확인함
9. 테스트 계정
   - 테스트 계정은 가입 화면을 거치지 않고 프로필 기수를 `test-account`로 넣어 만듦 (가입 요청에서는 이 기수를 거절함). 기준은 DB-07 3.5
   - 생성 스크립트의 실행 계정은 앱 계정

## 4. 접속 수 확인 (인프라 담당과 함께)

배포 설정 (`infra/ansible`)

- 앱: `POSTGRES_POOL_MAX_SIZE=0`이라 Django 연결 풀을 쓰지 않음. 요청마다 연결을 열고 끝나면 닫음 (`CONN_MAX_AGE` 0)
- PgBouncer: 세션 풀링(`pool_mode = session`). 앱 연결이 열려 있는 동안 조정 서버 연결 하나를 잡음. 앱이 연결을 닫으면 풀로 돌아감
- PgBouncer 설정에 없는 값은 기본값을 씀: 조정 서버 연결 풀 20개(`default_pool_size`), 앱 연결 100개(`max_client_conn`), 대기 120초(`query_wait_timeout`)
- DB-05 7.3은 트랜잭션 풀링과 대기 30초를 전제로 함. 세션 풀링에서도 동작에는 문제가 없음

확인할 값

- 조정 서버 연결: 앱 서버 3대 × 풀 20 = 최대 60. 조정 서버 `max_connections`(기본 100)가 이 값과 관리 작업 여유분, game01의 기존 서비스가 쓰는 연결을 합친 것보다 커야 함
- 한 앱 서버에서 동시에 처리하는 요청이 20을 넘으면 넘는 요청은 PgBouncer에서 기다림. 소켓 연결을 오래 잡는 실시간 서버(채팅, 이동)가 있는 서버는 풀 크기를 인프라 담당과 정함
- 행사 중 확인: game01에서 `SELECT usename, state, count(*) FROM pg_stat_activity WHERE datname = 'christmas' GROUP BY 1, 2;`

## 5. 행사 중 운영 모드 전환

- ①에서 시작하고, 부하가 문제 될 때만 ② 또는 ③으로 감
- 모든 SQL은 DB-05 7.6의 블록을 game01에 직접 접속해 `psql -v ON_ERROR_STOP=1`로 순서대로 실행. 블록의 `<…주소>`는 실제 서버 이름으로 바꿈
- 실행 계정: citus-single, citus-scale-out·scale-in(데이터 서버 등록·해제)은 슈퍼유저. citus-apply, mode-fk, citus-revert는 테이블 소유자인 관리 계정

| 전환 | 실행 | 시험 소요 시간 |
|---|---|---|
| ① → ② | citus-single → citus-apply → mode-fk | 4–25초 |
| ② → ③ | 데이터 서버 준비 → citus-scale-out | 15–37초 |
| ③ → ② | citus-scale-in | 17–57초 |
| ② → ① | citus-revert → mode-fk | 2–4초 |

미리 할 일 (②③ 가능성이 있으면 행사 전)

- 조정 서버 설정: `shared_preload_libraries`에 `citus`, `max_worker_processes` 40 이상. 기본값 8이면 같은 서버에 Citus를 쓰는 DB가 여러 개일 때 재분배 작업이 시작되지 못하고 멈춤 (시험에서 확인)
- 두 값 모두 서버 재시작이 필요함. game01은 미니게임 서버와 기존 DB가 함께 있으므로 재시작 시점을 정해 행사 전에 바꿔 둠
- 모든 서버의 `max_prepared_transactions`가 0보다 큼 (여러 서버에 걸친 트랜잭션의 2단계 커밋)
- ③ 데이터 서버 준비 (worker01, worker02 각각)
  - 운영 DB와 같은 이름의 DB, `CREATE EXTENSION citus`
  - 관리 계정·앱 계정을 game01과 같은 이름·비밀번호로 만듦. Citus가 쿼리를 보낸 계정 이름 그대로 데이터 서버에 접속하기 때문
  - 접속 허용 목록(`pg_hba.conf`)은 game01과 다른 데이터 서버의 주소만 받음. 조각을 옮길 때 데이터 서버끼리도 접속함
  - 등록 뒤 `SELECT * FROM citus_check_cluster_node_health();`가 모두 true

전환 순서

1. 앱 서비스를 모두 멈춤 (인프라 담당). 진행 중 요청이 끝났는지 `pg_stat_activity`로 확인
2. 기준값 기록: DB-05 7.6 "전환마다 확인" 1·3번 (행 수·잔액 합계, 제약·색인 수)
3. 블록 실행. 오류로 멈추면 다음 블록으로 넘어가지 않고 외래키(mode-fk 대상)와 Citus 등록 상태(`citus_tables`)를 확인한 뒤, 같은 블록을 다시 실행하거나 이전 모드로 되돌림
4. 확인: DB-05 7.6 "전환마다 확인" 1–4번이 기준값과 같음. 앱 계정으로 3장 6단계의 권한 확인을 다시 실행
5. 앱 서비스 재개. PgBouncer를 거친 앱 계정의 읽기·쓰기 확인

되돌리기

- ③ → ② → ① 순서. 시작 전 모든 서버에서 `SELECT count(*) FROM pg_prepared_xacts;`가 0
- 데이터 서버가 멈춘 상태에서는 ③ → ②를 할 수 없음. 먼저 데이터 서버를 살림 (DB-05 7.5)

## 6. 행사 뒤

| 시점 | 할 일 | 근거 |
|---|---|---|
| 12/24 18:00 이후 | 지연 결과·미확정 건 조회와 처리 | DB-05 3.8 |
| 집계 전 | 테스트 기수 계정 일괄 비활성화 | DB-07 3.5 |
| 집계 | 검증 쿼리 통과 뒤 KPI·순위 집계 | DB-08 |
| 2027.01.06 18:00 전 | 미확정 건 처리, 검증, 비식별 통계 추출을 마친 뒤 이벤트 원본 삭제 | DB-08 7장, DB-07 13장 |

## 7. 막히면

| 증상 | 원인 | 조치 |
|---|---|---|
| citus-apply에서 `syntax error at or near ".."` | 덤프·복원 없이 `migrate`만 한 DB | 3장 4단계를 거친 DB인지 확인 |
| 재분배가 멈추고 진행 안 됨 | `max_worker_processes` 부족 | 40 이상으로 올리고 재시작 |
| 권한 문장이 `parallel DDL access`로 거절 | 분산·참조 테이블에 한 번에 권한 부여 | `SET citus.multi_shard_modify_mode TO 'sequential';` 뒤 다시 실행 |
| 앱에서 `modifying the partition value of rows is not allowed` | 분산 테이블을 행 전체로 저장하는 코드 | 해당 저장을 바뀐 칸만 저장하도록 고침 (DB-05 7.3 쿼리 작성 규칙) |
| 앱 접속이 오래 기다림 | PgBouncer 풀 부족 | 4장 값 확인 |
