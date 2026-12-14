#!/usr/bin/env python3
"""botyaragames - Mini Games Hub"""

import sys
import pygame
from core.engine import Engine


def main():
    pygame.init()
    engine = Engine()
    if "--smoke-test" in sys.argv:
        from games.registry import create_game, get_registered_games
        assert set(get_registered_games()) == {
            "tic_tac_toe", "pong", "reaction", "connect4", "snake", "memory",
            "gomoku", "reversi", "twenty48", "breakout", "minesweeper",
        }
        engine.current_scene.update(0.016)
        engine.current_scene.draw(engine.screen)
        # Instantiate every game once so layout/rendering errors fail the build.
        for game_id in get_registered_games():
            scene = create_game(game_id, engine, "local")
            if scene:
                scene.on_enter()
                scene.update(0.016)
                scene.draw(engine.screen)
                scene.on_exit()
    else:
        engine.run()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
