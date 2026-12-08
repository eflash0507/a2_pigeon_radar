import 'dart:io';

import 'package:flutter/material.dart';
import 'package:window_manager/window_manager.dart';

import 'theme/app_theme.dart';

Future<void> configureRadarWindow() async {
  if (!Platform.isWindows) return;
  await windowManager.ensureInitialized();
  await windowManager.waitUntilReadyToShow(
    const WindowOptions(
      size: Size(390, 560),
      minimumSize: Size(320, 340),
      center: true,
      backgroundColor: appWindowBackground,
      titleBarStyle: TitleBarStyle.hidden,
      title: 'A2 pigeon radar',
      alwaysOnTop: true,
    ),
  );
  await windowManager.setPreventClose(true);
  await windowManager.setOpacity(0.7);
  await windowManager.show();
  await windowManager.focus();
}
