import 'dart:math' as math;

import 'package:flutter/widgets.dart';
import 'package:window_manager/window_manager.dart';

// Logical pixels: two readable cards plus faction gap and page padding.
const radarMinimumCardWidth = 296.0;
const radarReferenceCardWidth = 366.0;
const radarWideBreakpoint = radarMinimumCardWidth * 2 + 16 + 24;

enum RadarViewMode {
  farm(Size(390, 560), Size(320, 340)),
  raid(Size(1560, 480), Size(800, 260)),
  watch(Size(520, 144), Size(320, 120));

  const RadarViewMode(this.preferredSize, this.minimumSize);

  final Size preferredSize;
  final Size minimumSize;
}

// The page serializes mode choices. This helper changes window geometry only.
Future<void> applyRadarViewMode(
  RadarViewMode mode, {
  required RadarViewMode previous,
}) async {
  final before = await windowManager.getBounds();
  final origin = await calcWindowPosition(Size.zero, Alignment.topLeft);
  final end = await calcWindowPosition(Size.zero, Alignment.bottomRight);
  final originCheck = await calcWindowPosition(Size.zero, Alignment.topLeft);
  final workArea = Rect.fromPoints(origin, end);
  if (origin != originCheck ||
      !before.isFinite ||
      before.isEmpty ||
      !workArea.isFinite ||
      end.dx <= origin.dx ||
      end.dy <= origin.dy) {
    throw const FormatException('Window work area unavailable or changed.');
  }

  Size fit(Size size) => Size(
    math.min(size.width, workArea.width),
    math.min(size.height, workArea.height),
  );
  final size = fit(mode.preferredSize);
  final target = Rect.fromLTWH(
    before.left.clamp(workArea.left, workArea.right - size.width),
    before.top.clamp(workArea.top, workArea.bottom - size.height),
    size.width,
    size.height,
  );
  final wasMaximized = await windowManager.isMaximized();
  try {
    if (wasMaximized) await windowManager.unmaximize();
    await windowManager.setMinimumSize(fit(mode.minimumSize));
    await windowManager.setBounds(target);
  } catch (_) {
    // Keep the original error; restoring geometry is best effort only.
    try {
      await windowManager.setMinimumSize(fit(previous.minimumSize));
    } catch (_) {}
    try {
      await windowManager.setBounds(before);
    } catch (_) {}
    if (wasMaximized) {
      try {
        await windowManager.maximize();
      } catch (_) {}
    }
    rethrow;
  }
}
