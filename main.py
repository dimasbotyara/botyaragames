#!/usr/bin/env python3
"""botyaragames - Mini Games Hub"""

import sys
import pygame
from core.engine import Engine


def main():
    pygame.init()
    engine = Engine()
    if "--smoke-test" in sys.argv:
        from games.registry import get_registered_games
        assert set(get_registered_games()) == {"tic_tac_toe", "pong", "reaction",
                                              "connect4", "snake", "memory"}
        engine.current_scene.update(0.016)
        engine.current_scene.draw(engine.screen)
    else:
        engine.run()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()