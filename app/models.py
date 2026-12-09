from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


PageFormat = Literal["A3", "A4"]
SheetLayout = Literal["single", "split"]
VisualStyle = Literal["modern", "classic", "gradient"]
ArrowPlacement = Literal["auto", "bottom", "top", "left", "right", "between", "both_sides", "side_blocks"]

ArrowType = Literal[
    "none",
    # Straight 8 directions
    "left",
    "right",
    "up",
    "down",
    "up_left",
    "up_right",
    "down_left",
    "down_right",
    # Curved turn arrows
    "turn_up_left",
    "turn_up_right",
    "turn_down_left",
    "turn_down_right",
    "uturn_left",
    "uturn_right",
    # Stairs + direction
    "stairs_up_right",
    "stairs_up_left",
    "stairs_down_right",
    "stairs_down_left",
    # Double / Fork
    "left_right",
    "up_down",
    "fork_left_up",
    "fork_right_up",
    "fork_left_right_up",
]


ARROW_CATALOG: list[dict] = [
    {"id": "none", "label": "Без стрелки", "group": "Базовые", "symbol": "∅"},
    {"id": "left", "label": "Влево", "group": "Прямые", "symbol": "←"},
    {"id": "right", "label": "Вправо", "group": "Прямые", "symbol": "→"},
    {"id": "up", "label": "Прямо / Вверх", "group": "Прямые", "symbol": "↑"},
    {"id": "down", "label": "Вниз", "group": "Прямые", "symbol": "↓"},
    {"id": "up_left", "label": "Вверх-влево", "group": "Диагональ", "symbol": "↖"},
    {"id": "up_right", "label": "Вверх-вправо", "group": "Диагональ", "symbol": "↗"},
    {"id": "down_left", "label": "Вниз-влево", "group": "Диагональ", "symbol": "↙"},
    {"id": "down_right", "label": "Вниз-вправо", "group": "Диагональ", "symbol": "↘"},
    {"id": "turn_up_left", "label": "Прямо и налево", "group": "Повороты", "symbol": "↰"},
    {"id": "turn_up_right", "label": "Прямо и направо", "group": "Повороты", "symbol": "↱"},
    {"id": "turn_down_left", "label": "Вниз и налево", "group": "Повороты", "symbol": "↵"},
    {"id": "turn_down_right", "label": "Вниз и направо", "group": "Повороты", "symbol": "↳"},
    {"id": "uturn_left", "label": "Разворот налево", "group": "Повороты", "symbol": "↶"},
    {"id": "uturn_right", "label": "Разворот направо", "group": "Повороты", "symbol": "↷"},
    {"id": "stairs_up_right", "label": "Лестница вверх ↗", "group": "Лестницы", "symbol": "🪜↗"},
    {"id": "stairs_up_left", "label": "Лестница вверх ↖", "group": "Лестницы", "symbol": "🪜↖"},
    {"id": "stairs_down_right", "label": "Лестница вниз ↘", "group": "Лестницы", "symbol": "🪜↘"},
    {"id": "stairs_down_left", "label": "Лестница вниз ↙", "group": "Лестницы", "symbol": "🪜↙"},
    {"id": "left_right", "label": "В обе стороны", "group": "Двойные", "symbol": "↔"},
    {"id": "up_down", "label": "Вверх и вниз", "group": "Двойные", "symbol": "↕"},
    {"id": "fork_left_up", "label": "Прямо и налево", "group": "Двойные", "symbol": "↰↑"},
    {"id": "fork_right_up", "label": "Прямо и направо", "group": "Двойные", "symbol": "↑↱"},
    {"id": "fork_left_right_up", "label": "Прямо, влево, вправо", "group": "Двойные", "symbol": "←↑→"},
]


MULTI_DIR_BRANCHES: dict[str, tuple[str, ...]] = {
    "fork_left_up": ("left", "up"),
    "fork_right_up": ("up", "right"),
    "fork_left_right_up": ("left", "up", "right"),
    "left_right": ("left", "right"),
    "up_down": ("up", "down"),
}


class DirectionalLabels(BaseModel):
    up: str = ""
    down: str = ""
    left: str = ""
    right: str = ""


class SubSignBlock(BaseModel):
    top_text: str = ""
    main_text: str = ""
    bottom_text: str = ""
    arrow: ArrowType = "none"
    arrow_placement: ArrowPlacement = "auto"
    duplicate_arrow: bool = False
    letter_spacing: float = 0.0
    line_spacing: float = 0.14
    text_scale_x: float = 1.0
    text_scale_y: float = 1.0
    dir_labels: Optional[DirectionalLabels] = None


class SignPanel(BaseModel):
    top_text: str = ""
    main_text: str = "[АУДИТОРИЯ]"
    bottom_text: str = ""
    arrow: ArrowType = "right"
    arrow_placement: ArrowPlacement = "auto"
    duplicate_arrow: bool = False
    uppercase: bool = True
    letter_spacing: float = 0.0
    line_spacing: float = 0.14
    text_scale_x: float = 1.0
    text_scale_y: float = 1.0
    dir_labels: Optional[DirectionalLabels] = None
    secondary: Optional[SubSignBlock] = None


class SheetConfig(BaseModel):
    id: str = "sheet-1"
    name: str = ""
    format: PageFormat = "A4"
    layout: SheetLayout = "single"
    style: VisualStyle = "modern"
    shared_header: str = ""
    shared_footer: str = ""
    left: SignPanel = Field(default_factory=SignPanel)
    right: SignPanel = Field(
        default_factory=lambda: SignPanel(
            top_text="[ГРУППА 2]",
            main_text="[АУД. 2]",
            bottom_text="",
            arrow="right",
            arrow_placement="auto",
        )
    )


class ExportRequest(BaseModel):
    sheets: list[SheetConfig]
    format_filter: Optional[PageFormat] = None
