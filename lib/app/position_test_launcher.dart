import 'dart:async';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';

// One transient diagnostic view per Flutter process, shared by its backend
// and the optional test window. No capture is started by reading this file.
String positionTestSnapshotPath() =>
    '${Directory.systemTemp.path}${Platform.pathSeparator}A2PigeonPosition-$pid.json';

abstract interface class PositionTestLauncher {
  Future<void> open();
}

// Opt-in local diagnostic build. Normal builds have no external test launcher.
final positionTestLauncherProvider = Provider<PositionTestLauncher?>((ref) {
  const script = String.fromEnvironment('A2_POSITION_TEST_LAUNCHER');
  return Platform.isWindows && script.isNotEmpty
      ? LocalPositionTestLauncher(script)
      : null;
});

class LocalPositionTestLauncher implements PositionTestLauncher {
  const LocalPositionTestLauncher(this.scriptPath);
  final String scriptPath;

  @override
  Future<void> open() async {
    final script = File(scriptPath);
    if (!script.isAbsolute || !await script.exists()) {
      throw const FileSystemException('Position test launcher unavailable');
    }
    final systemRoot = Platform.environment['SystemRoot'];
    if (systemRoot == null || systemRoot.isEmpty) {
      throw const FileSystemException('Windows runtime unavailable');
    }
    final process = await Process.start(
      '$systemRoot\\System32\\WindowsPowerShell\\v1.0\\powershell.exe',
      [
        '-NoProfile',
        '-NonInteractive',
        '-WindowStyle',
        'Hidden',
        '-File',
        script.path,
        '-SharedPath',
        positionTestSnapshotPath(),
      ],
      workingDirectory: script.parent.path,
      runInShell: false,
    );
    // Drain without retaining diagnostics or player data in Flutter.
    unawaited(process.stdout.drain<void>());
    unawaited(process.stderr.drain<void>());
    try {
      final code = await process.exitCode.timeout(const Duration(seconds: 15));
      if (code != 0) {
        throw ProcessException(
          'position-test',
          const [],
          'Launch failed',
          code,
        );
      }
    } on TimeoutException {
      process.kill(); // Only our short-lived launcher, never the test window.
      rethrow;
    }
  }
}
