"""Hand -> pen for the drawing apps (Air Drawing, and on the projector Air Drawing and Animal colouring). Mixed into
MainWindow, which owns the drawing state, the gesture detectors and the canvas."""
import time

from . import config
from .gesture import index_extension, pinch_point


class DrawingInput:
    def _update_drawing(self, det, surface=None):
        """Pinch mode: pointer = thumb/index midpoint, pen down only while pinched. Always mode: index tip, pen always
        down. Point mode: index tip, pen down while the index finger is straight, lifted when it is curled.
        On a projector `surface` supplies the mapping and the colour palette, which the pen must not draw on; with two
        cameras calibrated (Air Drawing on the projector) the pen is down exactly while the fingertip touches the wall."""
        mapper = self.mapper if surface is None else surface.mapper
        pinching = self.pinch.update(det.landmarks_px)
        pointing = self.point.update(det.landmarks_px)
        now = time.monotonic()
        if det.landmarks_px is None:
            self.state.update(None)
            self.canvas.pinching = False
            if surface is not None:
                surface.on_palette(None, now)
            return
        style = 1 if self.mode == 7 else self.draw_style     # a brush paints wherever the finger is
        touch = surface.pen_down(now) if self.mode == 3 else None
        if touch is not None:
            style = 2                                        # the index tip is the pen
        raw = pinch_point(det.landmarks_px) if style == 0 else det.tip_px
        point = mapper.map(raw)
        pen_down = (pinching, True, pointing)[style] if touch is None else touch
        if self.mode == 7:
            pen_down = index_extension(det.landmarks_px) > config.BRUSH_LIFT_RATIO     # curl the finger / make a fist = lift
        if surface is not None and surface.on_palette(point, now):
            pen_down = False
        self.state.update(point, pen_down=pen_down)
        self.canvas.pinching = style != 1 and pen_down      # the cursor turns green while the pen is down

    def _on_draw_mode(self, row: int):
        self.draw_style = row
        self.settings.setValue("draw_style", row)
        self.state.end_stroke()
