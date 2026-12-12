import 'dart:io';

import 'package:window_manager/window_manager.dart';

import 'theme/app_theme.dart';
import 'window_layout.dart';
import 'window_opacity.dart';

Future<void> configureRadarWindow() async {
  if (!Platform.isWindows) return;
  await windowManager.ensureInitialized();
  await windowManager.waitUntilReadyToShow(
    WindowOptions(
      size: RadarViewMode.farm.preferredSize,
      minimumSize: RadarViewMode.farm.minimumSize,
      center: true,
      backgroundColor: appWindowBackground,
      titleBarStyle: TitleBarStyle.hidden,
      title: 'A2 pigeon radar',
      alwaysOnTop: true,
    ),
  );
  await applyRadarViewMode(RadarViewMode.farm, previous: RadarViewMode.farm);
  await windowManager.setPreventClose(true);
  await radarWindowOpacity.initialize();
  await windowManager.show();
  await windowManager.focus();
}
