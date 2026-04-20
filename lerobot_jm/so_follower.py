from lerobot.robots.robot import Robot

class SOFollower(Robot):
    config_class = None
    name = "so100_follower"
    def __init__(self, config):
        super().__init__(config)
    @property
    def is_connected(self): return False
    @property
    def is_calibrated(self): return True
    @property
    def action_features(self): return {}
    @property
    def observation_features(self): return {}
    def connect(self): pass
    def disconnect(self): pass
    def calibrate(self): pass
    def configure(self): pass
    def get_observation(self): return {}
    def send_action(self, action): pass

SO100Follower = SOFollower
SO101Follower = SOFollower
