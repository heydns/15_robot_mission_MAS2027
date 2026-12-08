# Group: 15
# Created: 2026-12-08
# Members: Kenzo Dubreuil
"""Passive objects of the environment: they have attributes but no behaviour.

- RadioactivityAgent: one per cell, gives the zone (z1/z2/z3) and a radioactivity level.
- WasteDisposalZone: the cell where red wastes are finally stored.
- WasteAgent: a waste of a given colour (green, yellow or red).
"""

import mesa

# Zone index -> (min, max) radioactivity, as in the project brief.
ZONE_RANGES = {1: (0.0, 0.33), 2: (0.33, 0.66), 3: (0.66, 1.0)}
# What a robot perceives: only the zone label, never the number (brief, Section 3.1).
ZONE_LABELS = {1: "low", 2: "medium", 3: "high"}

GREEN, YELLOW, RED = "green", "yellow", "red"
WASTE_COLORS = (GREEN, YELLOW, RED)


class RadioactivityAgent(mesa.Agent):
    """Passive agent placed on every cell. No step method."""

    def __init__(self, model, zone):
        super().__init__(model)
        self.zone = zone
        low, high = ZONE_RANGES[zone]
        self.radioactivity = model.random.uniform(low, high)

    @property
    def zone_label(self):
        return ZONE_LABELS[self.zone]


class WasteDisposalZone(mesa.Agent):
    """Marks the disposal cell (easternmost column, middle row in the reference configuration)."""

    def __init__(self, model):
        super().__init__(model)


class WasteAgent(mesa.Agent):
    """A waste. It is on the grid (pos is set) or carried by a robot (pos is None)."""

    def __init__(self, model, color):
        super().__init__(model)
        if color not in WASTE_COLORS:
            raise ValueError(f"Unknown waste colour: {color}")
        self.color = color
