from unittest import TestCase

from .motion import MotionController, world


class WinterLayoutTests(TestCase):
    def setUp(self):
        self.floor = world('campus')

    def hint(self, x, y):
        self.assertTrue(self.floor.walkable(x, y), (x, y))
        return MotionController(dict(floor='campus', x=x, y=y, dir='down')).hints()['nearbyId']

    def test_lobby_and_storage(self):
        self.assertNotIn('lift', self.floor.objects)
        self.assertNotIn('bull', self.floor.objects)
        for x, y in [(2113, 81), (2300, 831)]:
            self.assertIsNone(self.hint(x, y))
        # Existing manager and garland prompts overlap the opened side passage.
        for y in [846, 924]:
            self.assertNotIn(self.hint(2206.5, y), ('lift', 'bull'))
        for x in range(2218, 2370, 10):
            self.assertTrue(self.floor.walkable(x, 933))
            self.assertFalse(self.floor.walkable(x, 951))

    def test_delivery_props_leave_routes_open(self):
        for x,y in [(2080,55),(2159,62),(2300,856),(2235,852)]:
            self.assertFalse(self.floor.walkable(x,y))
        for start,end in [((2113,145),(2113,84)),((2060,90),(2186,90)),((2190,904),(2362,904))]:
            self.assertTrue(self.floor.clear(dict(zip(('x','y'),start)),dict(zip(('x','y'),end))))

    def test_board_blocks_only_its_base(self):
        # Both cutouts and the walking path behind remain reachable.
        for y in [624, 678]:
            self.assertIsNone(self.hint(2288, y))
            self.assertFalse(self.floor.walkable(2296, y))
            self.assertTrue(self.floor.walkable(2305, y))
        for y in [590, 730]:
            self.assertTrue(self.floor.clear(dict(x=2260, y=y), dict(x=2320, y=y)))

    def test_cabinets(self):
        for number, y in enumerate([377, 306, 235, 164], 1):
            self.assertEqual(self.hint(2280, y), f'arcade-{number}')
            self.assertNotEqual(self.hint(2189, y), f'arcade-{number}')
        self.assertIsNone(self.hint(2280, 93))
        self.assertTrue(self.floor.clear(dict(x=2280, y=93), dict(x=2280, y=455)))
