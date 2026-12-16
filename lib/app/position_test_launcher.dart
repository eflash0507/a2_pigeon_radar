import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart' show kReleaseMode;
import 'package:flutter_riverpod/flutter_riverpod.dart';

// One transient diagnostic view per Flutter process, shared by its backend
// and the optional test window. No capture is started by reading this file.
String positionTestSnapshotPath() =>
    '${Directory.systemTemp.path}${Platform.pathSeparator}A2PigeonPosition-$pid.json';

abstract interface class PositionTestLauncher {
  Future<void> open();
}

// The same directory selects the UI and the service, independent of the CWD.
String bundledWindow(String directory) =>
    '$directory/backend/prototypes/contact_distance_delta_002/installed_window.py';

String configuredPositionWindow(String directory) {
  const external = String.fromEnvironment('A2_POSITION_TEST_LAUNCHER');
  if (external.isNotEmpty) return external;
  const bundled = bool.fromEnvironment(
    'A2_BUNDLED_POSITION',
    defaultValue: kReleaseMode,
  );
  return Platform.isWindows && bundled ? bundledWindow(directory) : '';
}

final positionTestLauncherProvider = Provider<PositionTestLauncher?>((ref) {
  final directory = File(Platform.resolvedExecutable).parent.path;
  final script = configuredPositionWindow(directory);
  if (!Platform.isWindows || script.isEmpty) return null;
  if (script != bundledWindow(directory)) {
    return LocalPositionTestLauncher(script);
  }
  final launcher = InstalledPositionLauncher(directory);
  ref.onDispose(launcher.dispose);
  return launcher;
});

class InstalledPositionLauncher implements PositionTestLauncher {
  InstalledPositionLauncher(this.directory);
  final String directory;
  Process? _window;
  bool _disposed = false;

  @override
  Future<void> open() async {
    if (_disposed) throw const ProcessException('position', [], 'Closed');
    final old = _window;
    if (old != null) {
      try {
        old.stdin.writeln('show');
        await old.stdin.flush().timeout(const Duration(seconds: 2));
        return;
      } on IOException {
        await old.exitCode.timeout(const Duration(seconds: 2));
      }
    }
    final process =
        await Process.start('$directory/runtime/python/python.exe', [
          '-I',
          '-B',
          '-u',
          '-X',
          'utf8',
          bundledWindow(directory),
          '--shared',
          positionTestSnapshotPath(),
        ], workingDirectory: directory);
    if (_disposed) {
      process.kill();
      return;
    }
    _window = process;
    unawaited(process.stderr.drain<void>());
    unawaited(
      process.exitCode.then((_) {
        if (identical(_window, process)) _window = null;
      }),
    );
    try {
      final response = await process.stdout
          .transform(utf8.decoder)
          .transform(const LineSplitter())
          .first
          .timeout(const Duration(seconds: 15));
      if (response != 'ready') {
        throw const FormatException('Inspector not ready');
      }
    } on Object {
      if (identical(_window, process)) _window = null;
      process.kill();
      throw const ProcessException('position', [], 'Inspector launch failed');
    }
  }

  void dispose() {
    _disposed = true;
    final process = _window;
    _window = null;
    if (process != null) {
      unawaited(process.stdin.close().catchError((Object _) {}));
    }
  }
}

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
