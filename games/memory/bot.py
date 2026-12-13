"""Memory AI - remembers seen cards with a skill-dependent probability."""

import random

SKILL = {"easy": 0.55, "medium": 0.85, "hard": 1.0}
THINK_DELAY = {"easy": 0.9, "medium": 0.7, "hard": 0.5}


class MemoryBot:
    """A pair-matching bot with imperfect (or perfect) recall."""

    def __init__(self, difficulty="medium"):
        self.difficulty = difficulty
        self.skill = SKILL.get(difficulty, 0.85)
        self.memory = {}  # card index -> face

    def remember(self, index, face):
        """Record a revealed card, subject to the skill-based recall."""
        if random.random() < self.skill:
            self.memory[index] = face

    def forget(self, index):
        self.memory.pop(index, None)

    def choose_flip(self, deck, flipped, matched):
        """Pick the index of the next card to flip."""
        hidden = [i for i in range(len(deck))
                  if i not in matched and i not in flipped]

        if len(flipped) == 1:
            # Try to match the card that is currently face-up.
            first = next(iter(flipped))
            face = self.memory.get(first)
            candidates = [i for i in hidden if self.memory.get(i) == face]
            if face is not None and candidates:
                return random.choice(candidates)
        else:
            # Look for a remembered pair among hidden cards.
            by_face = {}
            for i in hidden:
                face = self.memory.get(i)
                if face is not None:
                    by_face.setdefault(face, []).append(i)
            pairs = [group[0] for group in by_face.values() if len(group) >= 2]
            if pairs:
                return random.choice(pairs)

        unknown = [i for i in hidden if i not in self.memory]
        return random.choice(unknown or hidden)
