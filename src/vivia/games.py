"""The game catalogue: the single place that lists what the menu offers (port of Vivia's Games.kt). To add a game,
write its view (a `View` subclass) and add one line here."""
import importlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Game:
    id: str
    label: str        # strings key of the name shown in the menu
    module: str       # module under src.vivia holding the view
    view: str         # class name of the view

    def create(self, shell):
        return getattr(importlib.import_module(f"{__package__}.{self.module}"), self.view)(shell)


ALL = [
    Game("draw", "game_draw", "draw_view", "DrawView"),
    Game("chess", "game_chess", "chess_view", "ChessView"),
    Game("color", "game_color", "color_view", "ColorView"),
    Game("piano", "game_piano", "piano_view", "PianoView"),
    Game("gomoku", "game_gomoku", "gomoku_view", "GomokuView"),
    Game("go", "game_go", "go_view", "GoView"),
    Game("keys", "game_keys", "keys_view", "KeyboardView"),
    Game("mole", "game_mole", "mole_view", "MoleView"),
    Game("bubble", "game_bubble", "bubble_view", "BubbleView"),
    Game("memory", "game_memory", "memory_view", "MemoryView"),
    Game("dots", "game_dots", "dots_view", "DotsView"),
    Game("count", "game_count", "count_view", "CountView"),
    Game("shapes", "game_shapes", "shapes_view", "ShapesView"),
    Game("dance", "game_dance", "dance_view", "DanceView"),
]


def by_id(game_id) -> Game | None:
    return next((g for g in ALL if game_id and g.id == str(game_id).lower()), None)
