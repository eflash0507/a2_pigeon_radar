import 'dart:async';
import 'dart:convert';
import 'dart:io';

import '../../../app/position_test_launcher.dart'
    show bundledWindow, configuredPositionWindow, positionTestSnapshotPath;

abstract interface class RadarSource {
  Stream<Map<String, Object?>> get messages;
  Future<void> open();
  Future<void> send(Map<String, Object?> command);
  Future<void> close();
  Future<void> dispose();
}

class RadarSourceException implements Exception {
  const RadarSourceException(this.code);
  final String code;
}

/// Bounded JSONL framing. Partial lines are never treated as complete messages.
class RadarMessageFramer {
  static const maxLineCharacters = 1024 * 1024;
  String _pending = '';

  List<Map<String, Object?>> add(String chunk) {
    final result = <Map<String, Object?>>[];
    var start = 0;
    while (start < chunk.length) {
      final newline = chunk.indexOf('\n', start);
      final end = newline < 0 ? chunk.length : newline;
      if (_pending.length + end - start > maxLineCharacters) {
        throw const FormatException('output_limit');
      }
      _pending += chunk.substring(start, end);
      if (newline < 0) break;
      final line = _pending.trim();
      _pending = '';
      if (line.isNotEmpty) {
        final value = jsonDecode(line);
        if (value is! Map<String, dynamic>) {
          throw const FormatException('invalid_message');
        }
        result.add(Map<String, Object?>.from(value));
      }
      start = end + 1;
    }
    return result;
  }
}

/// Launches our bundled Python service, never a shell or the game process.
class LocalRadarProcessSource implements RadarSource {
  /// Optional context lets tests exercise real processes in an isolated bundle.
  LocalRadarProcessSource({
    String? executableDirectory,
    String? workingDirectory,
    Map<String, String>? environment,
    String? positionTestLauncherPath,
    String positionTestPythonPath = const String.fromEnvironment(
      'A2_POSITION_TEST_PYTHON',
    ),
    String? positionTestOutputPath,
  }) : _positionTestLauncherPath =
           positionTestLauncherPath ??
           configuredPositionWindow(
             executableDirectory ??
                 File(Platform.resolvedExecutable).parent.path,
           ),
       _positionTestPythonPath = positionTestPythonPath,
       _positionTestOutputPath =
           positionTestOutputPath ?? positionTestSnapshotPath(),
       _executableDirectory =
           Directory(
             executableDirectory ??
                 File(Platform.resolvedExecutable).parent.path,
           ).absolute.path,
       _workingDirectory =
           Directory(workingDirectory ?? Directory.current.path).absolute.path,
       _environment = Map<String, String>.unmodifiable(
         environment ?? Platform.environment,
       );

  final String _positionTestLauncherPath;
  final String _positionTestPythonPath;
  final String _positionTestOutputPath;
  final String _executableDirectory;
  final String _workingDirectory;
  final Map<String, String> _environment;
  final _messages = StreamController<Map<String, Object?>>.broadcast(
    sync: true,
  );
  Process? _process;
  StreamSubscription<String>? _stdout;
  StreamSubscription<List<int>>? _stderr;
  Future<void>? _opening;
  Future<void>? _closing;
  bool _disposed = false;
  int _generation = 0;

  @override
  Stream<Map<String, Object?>> get messages => _messages.stream;

  @override
  Future<void> open() =>
      _opening ??= _open().whenComplete(() {
        _opening = null;
      });

  Future<void> _open() async {
    if (_disposed) throw const RadarSourceException('service_closed');
    final generation = _generation;
    final closing = _closing;
    if (closing != null) await closing;
    if (_disposed || generation != _generation) {
      throw const RadarSourceException('service_closed');
    }
    _closing = null;
    if (_process != null) return;
    final script = await _findService();
    await _clearPositionTestSnapshot();
    final candidates = await _pythonCandidates();
    for (final (executable, prefix) in candidates) {
      if (_disposed || generation != _generation) {
        throw const RadarSourceException('service_closed');
      }
      if (!await _isPython3(executable, prefix)) continue;
      if (_disposed || generation != _generation) {
        throw const RadarSourceException('service_closed');
      }
      try {
        // Dart3.7 process_win.cc L510-522 applies CREATE_NO_WINDOW to normal
        // attached processes with piped stdio. Do not use inheritStdio/shell.
        final process = await Process.start(
          executable,
          [...prefix, '-B', '-u', '-X', 'utf8', script.path],
          workingDirectory: script.parent.path,
          environment: {
            ..._environment,
            if (_positionTestLauncherPath.isNotEmpty)
              'A2_POSITION_TEST_OUTPUT': _positionTestOutputPath,
          },
          includeParentEnvironment: false,
          runInShell: false,
          mode: ProcessStartMode.normal,
        );
        if (_disposed || generation != _generation) {
          process.kill();
          await process.exitCode.timeout(const Duration(seconds: 1));
          throw const RadarSourceException('service_closed');
        }
        _process = process;
        final framer = RadarMessageFramer();
        _stdout = process.stdout
            .transform(utf8.decoder)
            .listen(
              (chunk) {
                if (!identical(_process, process)) return;
                try {
                  for (final message in framer.add(chunk)) {
                    if (!identical(_process, process)) break;
                    _messages.add(message);
                  }
                } on FormatException {
                  _fail('ipc_protocol_error', process);
                }
              },
              onError: (Object _) => _fail('ipc_protocol_error', process),
              onDone: () => _fail('service_exited', process),
            );
        // Drain diagnostics without retaining or exposing packet/user data.
        _stderr = process.stderr.listen(
          (_) {},
          onError: (Object _) => _fail('service_io_error', process),
        );
        unawaited(
          process.exitCode.then((_) {
            if (identical(_process, process)) _fail('service_exited', process);
          }),
        );
        return;
      } on ProcessException {
        continue;
      }
    }
    throw const RadarSourceException('python_unavailable');
  }

  Future<List<(String, List<String>)>> _pythonCandidates() async {
    if (_positionTestLauncherPath == bundledWindow(_executableDirectory)) {
      return [('$_executableDirectory/runtime/python/python.exe', <String>[])];
    }
    final configured = _environment['A2_RADAR_PYTHON']?.trim();
    if (configured != null && configured.isNotEmpty) {
      // An explicit override is authoritative, including when it is invalid.
      return [(File(configured).absolute.path, <String>[])];
    }
    // The local visual test needs OpenCV. Keep the usual runtime as fallback.
    final visualPython = _positionTestPythonPath;
    final visual =
        _positionTestLauncherPath.isNotEmpty &&
        visualPython.isNotEmpty &&
        File(visualPython).isAbsolute;
    final separator = Platform.pathSeparator;
    final runtime = '$_executableDirectory${separator}runtime';
    final bundled =
        await FileSystemEntity.type(runtime, followLinks: false) !=
            FileSystemEntityType.notFound ||
        await File(
          '$_executableDirectory${separator}installer${separator}dependencies.lock.json',
        ).exists();
    if (bundled) {
      // The package marker also catches a completely deleted private runtime.
      // Never hide a damaged installed runtime behind a system interpreter.
      final executable =
          File(
            '$runtime${separator}python${separator}python.exe',
          ).absolute.path;
      return [if (visual) (visualPython, <String>[]), (executable, <String>[])];
    }
    // A source checkout without a private runtime retains its developer setup.
    return [
      if (visual) (visualPython, <String>[]),
      (Platform.isWindows ? 'python.exe' : 'python3', <String>[]),
      if (Platform.isWindows) ('py.exe', <String>['-3']),
    ];
  }

  Future<File> _findService() async {
    if (_positionTestLauncherPath.isNotEmpty) {
      final launcher = File(_positionTestLauncherPath);
      final shared = File(
        '${launcher.parent.path}${Platform.pathSeparator}shared_service.py',
      );
      if (launcher.isAbsolute && await shared.exists()) return shared.absolute;
      throw const RadarSourceException('backend_missing');
    }
    final separator = Platform.pathSeparator;
    final candidates = [
      File(
        '$_executableDirectory${separator}backend${separator}radar_service.py',
      ),
      File('$_workingDirectory${separator}backend${separator}radar_service.py'),
    ];
    for (final candidate in candidates) {
      if (await candidate.exists()) return candidate.absolute;
    }
    throw const RadarSourceException('backend_missing');
  }

  Future<void> _clearPositionTestSnapshot() async {
    if (_positionTestLauncherPath.isEmpty) return;
    try {
      for (final suffix in ['', '.tmp']) {
        final output = File('$_positionTestOutputPath$suffix');
        if (await output.exists()) await output.delete();
      }
    } on FileSystemException {
      // A diagnostic-file problem must not interrupt the primary capture.
      // Readers independently reject old heartbeats.
    }
  }

  Future<bool> _isPython3(String executable, List<String> prefix) async {
    Process? process;
    try {
      process = await Process.start(
        executable,
        [
          ...prefix,
          '-B',
          '-X',
          'utf8',
          '-c',
          'import sys, struct; '
              'print("radar-python" if sys.version_info >= (3, 10) '
              'and (sys.platform != "win32" or struct.calcsize("P") == 8) '
              'else "unsupported")',
        ],
        workingDirectory: _workingDirectory,
        environment: _environment,
        includeParentEnvironment: false,
        runInShell: false,
        mode: ProcessStartMode.normal,
      );
      unawaited(process.stdin.close());
      final output = _boundedText(process.stdout);
      final errors = _boundedText(process.stderr);
      final result = await Future.wait<Object>([
        process.exitCode,
        output,
        errors,
      ]).timeout(const Duration(seconds: 3));
      return result[0] == 0 && (result[1] as String).trim() == 'radar-python';
    } on Object {
      return false;
    } finally {
      if (process != null) {
        process.kill();
        try {
          await process.exitCode.timeout(const Duration(seconds: 1));
        } on Object {
          /* Never wait indefinitely for a failed interpreter. */
        }
      }
    }
  }

  Future<String> _boundedText(Stream<List<int>> stream) async {
    final bytes = <int>[];
    await for (final chunk in stream) {
      if (bytes.length + chunk.length > 4096) {
        throw const FormatException('probe_output_limit');
      }
      bytes.addAll(chunk);
    }
    return utf8.decode(bytes, allowMalformed: false);
  }

  void _fail(String code, Process process) {
    if (_disposed || !identical(_process, process)) return;
    _messages.addError(RadarSourceException(code));
    unawaited(close());
  }

  @override
  Future<void> send(Map<String, Object?> command) async {
    final process = _process;
    if (process == null) throw const RadarSourceException('service_exited');
    try {
      process.stdin.writeln(jsonEncode(command));
      await process.stdin.flush().timeout(const Duration(seconds: 2));
    } on Object {
      throw const RadarSourceException('service_io_error');
    }
  }

  @override
  Future<void> close() {
    ++_generation;
    return _closing ??= _closeProcess();
  }

  Future<void> _closeProcess() async {
    final process = _process;
    _process = null;
    if (process == null) return;
    var exited = false;
    try {
      process.stdin.writeln(jsonEncode({'command': 'stop'}));
      process.stdin.writeln(jsonEncode({'command': 'quit'}));
      await process.stdin.flush().timeout(const Duration(seconds: 1));
      await process.stdin.close().timeout(const Duration(seconds: 1));
      await process.exitCode.timeout(const Duration(seconds: 3));
      exited = true;
    } on Object {
      process.kill();
      try {
        await process.exitCode.timeout(const Duration(seconds: 1));
        exited = true;
      } on Object {
        /* Child termination was requested; no unbounded wait. */
      }
    } finally {
      await _stdout?.cancel();
      await _stderr?.cancel();
      _stdout = null;
      _stderr = null;
      if (exited) await _clearPositionTestSnapshot();
    }
  }

  @override
  Future<void> dispose() async {
    if (_disposed) return;
    _disposed = true;
    final opening = _opening;
    if (opening != null) {
      try {
        await opening;
      } on Object {
        /* An interrupted startup is expected during close. */
      }
    }
    await close();
    await _messages.close();
  }
}
