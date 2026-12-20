"""Adaptive Desktop Layout Controller (Floating / Tiling / AI Flow) for AVOM Shell (AVOM-48)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from enum import Enum
from typing import Any


class LayoutMode(str, Enum):
    """Instant switchable desktop window management modes."""

    FLOATING = "floating"
    TILING = "tiling"
    AI_FLOW = "ai_flow"


@dataclass(frozen=True)
class ShellWindow:
    """Managed application or AI sandbox window inside AVOM Shell."""

    window_id: str
    app_id: str
    title: str
    role: str = "APP"  # APP | AI_AGENT | SANDBOX_PREVIEW
    x: int = 0
    y: int = 0
    w: int = 640
    h: int = 400
    focused: bool = False
    sandboxed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def windows_overlap(a: ShellWindow, b: ShellWindow) -> bool:
    """Return True if two windows have intersecting non-zero area."""
    if a.x + a.w <= b.x or b.x + b.w <= a.x:
        return False
    if a.y + a.h <= b.y or b.y + b.h <= a.y:
        return False
    return True


def _stack_vertical(
    windows: list[ShellWindow],
    ax: int,
    ay: int,
    aw: int,
    ah: int,
    gap: int,
) -> list[ShellWindow]:
    n = len(windows)
    if n == 0:
        return []
    total_gap = gap * (n - 1)
    slot_h = max(40, (ah - total_gap) // n)
    placed: list[ShellWindow] = []
    cur_y = ay
    for idx, win in enumerate(windows):
        h = (ay + ah - cur_y) if idx == n - 1 else slot_h
        placed.append(replace(win, x=ax, y=cur_y, w=aw, h=h))
        cur_y += h + gap
    return placed


def _master_stack(
    windows: list[ShellWindow],
    ax: int,
    ay: int,
    aw: int,
    ah: int,
    gap: int,
    master_ratio: float = 0.55,
) -> list[ShellWindow]:
    n = len(windows)
    if n == 0:
        return []
    if n == 1:
        return [replace(windows[0], x=ax, y=ay, w=aw, h=ah)]
    master_w = int((aw - gap) * master_ratio)
    stack_w = aw - gap - master_w
    master = replace(windows[0], x=ax, y=ay, w=master_w, h=ah)
    stacked = _stack_vertical(windows[1:], ax + master_w + gap, ay, stack_w, ah, gap)
    return [master, *stacked]


class LayoutModeController:
    """Computes deterministic non-overlapping window geometries per desktop mode."""

    def __init__(
        self,
        screen_width: int = 1920,
        screen_height: int = 1080,
        topbar_height: int = 36,
        gap: int = 12,
    ) -> None:
        if screen_width < 640 or screen_height < 360:
            raise ValueError("Screen dimensions must be at least 640x360")
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.topbar_height = topbar_height
        self.gap = gap
        self.mode: LayoutMode = LayoutMode.AI_FLOW
        self._windows: list[ShellWindow] = []

    @property
    def work_area(self) -> tuple[int, int, int, int]:
        wx = self.gap
        wy = self.topbar_height + self.gap
        ww = self.screen_width - 2 * self.gap
        wh = self.screen_height - self.topbar_height - 2 * self.gap
        return wx, wy, ww, wh

    def add_window(
        self,
        window_id: str,
        app_id: str,
        title: str,
        role: str = "APP",
        sandboxed: bool = True,
        focused: bool = True,
    ) -> ShellWindow:
        if role not in ("APP", "AI_AGENT", "SANDBOX_PREVIEW"):
            raise ValueError(f"Invalid role '{role}'")
        if focused:
            self._windows = [replace(w, focused=False) for w in self._windows]
        win = ShellWindow(
            window_id=window_id,
            app_id=app_id,
            title=title,
            role=role,
            focused=focused,
            sandboxed=sandboxed,
        )
        self._windows = [w for w in self._windows if w.window_id != window_id]
        self._windows.append(win)
        return win

    def remove_window(self, window_id: str) -> bool:
        before = len(self._windows)
        self._windows = [w for w in self._windows if w.window_id != window_id]
        return len(self._windows) < before

    def set_mode(self, mode: LayoutMode | str) -> LayoutMode:
        self.mode = LayoutMode(mode) if isinstance(mode, str) else mode
        return self.mode

    def compute_layout(self) -> list[ShellWindow]:
        """Compute active window coordinates clipped inside the usable desktop work area."""
        if not self._windows:
            return []
        wx, wy, ww, wh = self.work_area

        if self.mode == LayoutMode.FLOATING:
            cw = min(920, int(ww * 0.56))
            ch = min(560, int(wh * 0.62))
            base_x = wx + (ww - cw) // 3
            base_y = wy + (wh - ch) // 3
            step = 36
            out: list[ShellWindow] = []
            for idx, w in enumerate(self._windows):
                px = min(wx + ww - cw, base_x + idx * step)
                py = min(wy + wh - ch, base_y + idx * step)
                out.append(replace(w, x=px, y=py, w=cw, h=ch))
            return out

        if self.mode == LayoutMode.TILING:
            return _master_stack(self._windows, wx, wy, ww, wh, self.gap, master_ratio=0.55)

        # LayoutMode.AI_FLOW: split User Zone (left 68%) & AI Flow Zone (right 32%)
        user_wins = [w for w in self._windows if w.role == "APP"]
        ai_wins = [w for w in self._windows if w.role != "APP"]

        if user_wins and ai_wins:
            user_w = int((ww - self.gap) * 0.68)
            ai_w = ww - self.gap - user_w
            placed_user = _master_stack(user_wins, wx, wy, user_w, wh, self.gap, master_ratio=0.58)
            placed_ai = _stack_vertical(ai_wins, wx + user_w + self.gap, wy, ai_w, wh, self.gap)
            return [*placed_user, *placed_ai]
        if user_wins:
            return _master_stack(user_wins, wx, wy, ww, wh, self.gap, master_ratio=0.58)
        return _stack_vertical(ai_wins, wx, wy, ww, wh, self.gap)
