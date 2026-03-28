import threading
import time
from types import SimpleNamespace

from ui.desktop import ActionStatus, DesktopUI


class DummyWindow:
    def __init__(self):
        self.status_text = None
        self.latest_activity = None
        self.flash_messages = []

    def update_latest_activity(self, history):
        self.latest_activity = history

    def update_status(self, text):
        self.status_text = text

    def flash_status(self, message, color, duration=3000):
        self.flash_messages.append((message, color, duration))


class DummyScreenshotManager:
    def __init__(self, queue):
        self._queue = queue

    def get_queue(self):
        return self._queue


class DummyKeyPointsExtractor:
    def __init__(self, config, interval, result="ok.txt"):
        self.config = config
        self.interval = interval
        self.result = result
        self.screenshots_queue = []
        self.called = 0

    def extract_key_points(self):
        self.called += 1
        return self.result


class SlowKeyPointsExtractor(DummyKeyPointsExtractor):
    def __init__(self, config, interval, result="ok.txt", delay=0.2):
        super().__init__(config, interval, result=result)
        self.delay = delay

    def extract_key_points(self):
        self.called += 1
        time.sleep(self.delay)
        return self.result


def test_check_key_points_uses_latest_threshold_from_config():
    ui = DesktopUI.__new__(DesktopUI)
    ui.stop_event = threading.Event()
    ui.window = DummyWindow()
    ui.action_history = []
    ui.screenshot_manager = DummyScreenshotManager([{"x": 1}, {"x": 2}])
    ui.key_points_extractor = DummyKeyPointsExtractor({"keypoints_threshold": 2}, interval=5)

    ui.check_key_points()

    assert ui.key_points_extractor.interval == 2
    assert ui.key_points_extractor.called == 1


def test_update_ui_uses_latest_threshold_in_status_text():
    ui = DesktopUI.__new__(DesktopUI)
    ui.window = DummyWindow()
    ui.action_history = []
    ui.screenshot_manager = DummyScreenshotManager([{"x": 1}, {"x": 2}, {"x": 3}])
    ui.key_points_extractor = DummyKeyPointsExtractor({"keypoints_threshold": 4}, interval=15)
    ui._get_next_letter_time = lambda: "21:00:00"

    ui.update_ui()

    assert ui.key_points_extractor.interval == 4
    assert ui.window.status_text == "Screenshots: 3/4 | Letter: 21:00:00"


def test_update_ui_shows_key_points_extracting_state():
    ui = DesktopUI.__new__(DesktopUI)
    ui.window = DummyWindow()
    ui.action_history = []
    ui.screenshot_manager = DummyScreenshotManager([{"x": 1}, {"x": 2}, {"x": 3}])
    ui.key_points_extractor = DummyKeyPointsExtractor({"keypoints_threshold": 4}, interval=15)
    ui._key_points_in_progress = True
    ui._get_next_letter_time = lambda: "21:00:00"

    ui.update_ui()

    assert ui.window.status_text == "Screenshots: 3/4 | Key Points: Extracting... | Letter: 21:00:00"


def test_check_key_points_does_not_block_ui_thread():
    ui = DesktopUI.__new__(DesktopUI)
    ui.stop_event = threading.Event()
    ui.window = DummyWindow()
    ui.action_history = []
    ui.screenshot_manager = DummyScreenshotManager([{"x": 1}, {"x": 2}])
    ui.key_points_extractor = SlowKeyPointsExtractor({"keypoints_threshold": 2}, interval=2, delay=0.2)

    start = time.perf_counter()
    ui.check_key_points()
    elapsed = time.perf_counter() - start

    assert elapsed < 0.1
    assert ui.action_history[0].status == ActionStatus.PROCESSING

    time.sleep(0.25)

    assert ui.key_points_extractor.called == 1
    assert ui.action_history[0].status == ActionStatus.COMPLETED


def test_check_key_points_avoids_duplicate_background_extraction():
    ui = DesktopUI.__new__(DesktopUI)
    ui.stop_event = threading.Event()
    ui.window = DummyWindow()
    ui.action_history = []
    ui.screenshot_manager = DummyScreenshotManager([{"x": 1}, {"x": 2}])
    ui.key_points_extractor = SlowKeyPointsExtractor({"keypoints_threshold": 2}, interval=2, delay=0.2)

    ui.check_key_points()
    ui.check_key_points()
    time.sleep(0.25)

    assert ui.key_points_extractor.called == 1
