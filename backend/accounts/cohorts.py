"""Enrollment choices and avatars shared by every cohort in a course."""
COHORT_CHOICES = (
    ("mlo-1", "MLO 1기"), ("mlo-2", "MLO 2기"), ("mlo-3", "MLO 3기"),
    ("skn-36", "SKN 36기"),
    ("aio-4", "AIO 4기"), ("aio-5", "AIO 5기"),
)
COHORT_FORM_CHOICES = (
    ("", "과정·기수를 선택해 주세요"),
    *((course.upper(), tuple(item for item in COHORT_CHOICES if item[0].startswith(f"{course}-")))
      for course in ("mlo", "skn", "aio")),
)
COURSE_AVATARS = {"mlo": ("male-1", "female-2"), "skn": ("male-2", "female-1"), "aio": ("male-2", "female-1"),
                  # 가입 화면에 없는 테스트 기수(test-account). 모든 캐릭터를 고를 수 있다.
                  "test": ("male-1", "male-2", "female-1", "female-2")}


def course_for_cohort(cohort):
    # 가입 선택지에서 뺀 기수의 계정도 과정은 그대로 알 수 있어야 캐릭터를 고를 수 있다.
    course = cohort.split("-", 1)[0]
    return course if course in COURSE_AVATARS else ""


def allowed_avatars(cohort):
    return COURSE_AVATARS.get(course_for_cohort(cohort), ())
