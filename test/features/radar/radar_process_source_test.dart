import 'dart:async';
import 'dart:io';

import 'package:a2_ef_radar/features/radar/data/radar_process_source.dart';
import 'package:flutter_test/flutter_test.dart';

const _fixtureService = r'''
import json, os, struct, sys

position_output = os.environ.get("A2_POSITION_TEST_OUTPUT")
position_existed = bool(position_output and os.path.exists(position_output))
if position_output:
    with open(position_output, "w", encoding="utf-8") as position_file:
        position_file.write("current diagnostic view")

def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)

emit({"type": "ready", "pid": os.getpid(), "executable": sys.executable,
      "version": list(sys.version_info[:2]), "pointerBits": struct.calcsize("P") * 8,
      "noBytecode": sys.dont_write_bytecode, "utf8": sys.flags.utf8_mode,
      "isolated": sys.flags.isolated, "siteImported": "site" in sys.modules,
      "script": os.path.abspath(__file__), "positionOutput": position_output,
      "positionExisted": position_existed})
for line in sys.stdin:
    command = json.loads(line)
    with open(os.environ["RADAR_TEST_LOG"], "a", encoding="utf-8") as log:
        log.write(command["command"] + "\n")
    if command["command"] in ("quit", "exit"):
        break
    if command["command"] == "stop":
        emit({"type": "status", "status": "stopped"})
    else:
        emit({"type": "echo", "value": command.get("value")})
''';

Matcher sourceError(String code) =>
    isA<RadarSourceException>().having((error) => error.code, 'code', code);

void main() {
  final privateRuntime = Platform.environment['A2_RADAR_TEST_RUNTIME'];
  late String pythonExecutable;
  late Directory bundle;
  late File log;
  late Map<String, String> environment;
  final sources = <LocalRadarProcessSource>[];

  LocalRadarProcessSource makeSource({
    String positionTestLauncherPath = '',
    String? positionTestOutputPath,
    String positionTestPythonPath = '',
  }) {
    final source = LocalRadarProcessSource(
      executableDirectory: bundle.path,
      workingDirectory: bundle.path,
      environment: environment,
      positionTestLauncherPath: positionTestLauncherPath,
      positionTestOutputPath: positionTestOutputPath,
      positionTestPythonPath: positionTestPythonPath,
    );
    sources.add(source);
    return source;
  }

  Future<Map<String, Object?>> start(LocalRadarProcessSource source) async {
    final ready = source.messages
        .firstWhere((message) => message['type'] == 'ready')
        .timeout(const Duration(seconds: 5));
    await source.open();
    return ready;
  }

  setUpAll(() async {
    final candidate =
        Platform.environment['A2_RADAR_TEST_PYTHON'] ??
        (Platform.isWindows ? 'python.exe' : 'python3');
    final result = await Process.run(candidate, [
      '-B',
      '-c',
      'import sys; print(sys.executable)',
    ], runInShell: false);
    expect(
      result.exitCode,
      0,
      reason: 'A real Python is required for IPC tests.',
    );
    pythonExecutable = File((result.stdout as String).trim()).absolute.path;
  });

  setUp(() async {
    bundle = await Directory.systemTemp.createTemp('A2 radar ély ');
    final backend = await Directory('${bundle.path}/backend').create();
    await File(
      '${backend.path}/radar_service.py',
    ).writeAsString(_fixtureService);
    log = File('${bundle.path}/commands.log');
    environment =
        Map<String, String>.from(Platform.environment)
          ..remove('PYTHONHOME')
          ..remove('PYTHONPATH')
          ..['A2_RADAR_PYTHON'] = pythonExecutable
          ..['RADAR_TEST_LOG'] = log.path;
  });

  tearDown(() async {
    for (final source in sources) {
      await source.dispose();
    }
    sources.clear();
    await bundle.delete(recursive: true);
  });

  test(
    'configured local runner shares a fresh view and clears it after exit',
    () async {
      final diagnostic =
          await Directory('${bundle.path}/test position ély').create();
      final launcher = File('${diagnostic.path}/launch.ps1');
      await launcher.writeAsString('# local test fixture');
      final shared = File('${diagnostic.path}/shared_service.py');
      await shared.writeAsString(_fixtureService);
      final output = File('${bundle.path}/position partagée.json');
      await output.writeAsString('obsolete view');
      final unrelated = File('${bundle.path}/keep.txt');
      await unrelated.writeAsString('keep');
      final source = makeSource(
        positionTestLauncherPath: launcher.path,
        positionTestOutputPath: output.path,
      );
      final ready = await start(source);
      expect(File(ready['script']! as String).uri, shared.absolute.uri);
      expect(ready['positionOutput'], output.path);
      expect(ready['positionExisted'], isFalse);
      expect(await output.readAsString(), 'current diagnostic view');
      await source.close();
      expect(await output.exists(), isFalse);
      expect(await unrelated.readAsString(), 'keep');
      final second = await start(source);
      expect(second['positionExisted'], isFalse);
      await source.close();
      expect(await output.exists(), isFalse);
    },
  );

  test(
    'visual Python is available only in the local diagnostic build',
    () async {
      environment.remove('A2_RADAR_PYTHON');
      await Directory('${bundle.path}/runtime/python').create(recursive: true);
      await File(
        '${bundle.path}/shared_service.py',
      ).writeAsString(_fixtureService);
      final source = makeSource(
        positionTestLauncherPath: '${bundle.path}/launch.ps1',
        positionTestOutputPath: '${bundle.path}/position.json',
        positionTestPythonPath: pythonExecutable,
      );
      expect((await start(source))['executable'], pythonExecutable);
      await source.close();
      await expectLater(
        makeSource(positionTestPythonPath: pythonExecutable).open(),
        throwsA(sourceError('python_unavailable')),
      );
    },
  );

  test(
    'missing configured diagnostic runner never silently uses normal service',
    () async {
      final source = makeSource(
        positionTestLauncherPath: '${bundle.path}/diagnostic/launch.ps1',
        positionTestOutputPath: '${bundle.path}/position.json',
      );
      await expectLater(source.open(), throwsA(sourceError('backend_missing')));
      expect(await log.exists(), isFalse);
    },
  );

  test(
    'ordinary source keeps the normal service without a diagnostic output',
    () async {
      final source = makeSource();
      final ready = await start(source);
      expect(ready['positionOutput'], isNull);
      expect(
        File(ready['script']! as String).uri,
        File('${bundle.path}/backend/radar_service.py').absolute.uri,
      );
      await source.close();
    },
  );

  test(
    'explicit override wins over a broken private runtime and supports UTF8',
    () async {
      await Directory('${bundle.path}/runtime/python').create(recursive: true);
      final source = makeSource();
      final ready = await start(source);
      expect(ready['executable'], pythonExecutable);
      expect(
        File(ready['script']! as String).uri,
        File('${bundle.path}/backend/radar_service.py').absolute.uri,
      );
      expect(ready['noBytecode'], isTrue);
      expect(ready['utf8'], 1);
      if (Platform.isWindows) expect(ready['pointerBits'], 64);
      final echo = source.messages.firstWhere(
        (message) => message['type'] == 'echo',
      );
      await source.send({'command': 'echo', 'value': 'Петоводка — Ély'});
      expect(
        (await echo.timeout(const Duration(seconds: 3)))['value'],
        'Петоводка — Ély',
      );
      await source.close();
      expect(await log.readAsLines(), ['echo', 'stop', 'quit']);
      expect(Process.killPid(ready['pid']! as int), isFalse);
      expect(
        await Directory('${bundle.path}/backend/__pycache__').exists(),
        isFalse,
      );
    },
  );

  test(
    'private runtime launches without Python on PATH or global configuration',
    () async {
      final destination = await Directory(
        '${bundle.path}/runtime/python',
      ).create(recursive: true);
      final origin = Directory(privateRuntime!).absolute;
      await for (final entity in origin.list(
        recursive: true,
        followLinks: false,
      )) {
        final relative = entity.path.substring(origin.path.length + 1);
        final output = '${destination.path}${Platform.pathSeparator}$relative';
        if (entity is Directory) {
          await Directory(output).create(recursive: true);
        } else if (entity is File) {
          await File(output).parent.create(recursive: true);
          await entity.copy(output);
        } else {
          fail('The private runtime fixture must not contain links.');
        }
      }
      environment
        ..remove('A2_RADAR_PYTHON')
        ..['PATH'] = '${environment['SystemRoot']}\\System32'
        ..['PYTHONHOME'] = '${bundle.path}/not-a-python-home'
        ..['PYTHONPATH'] = '${bundle.path}/not-a-module-directory';
      final source = makeSource();
      final ready = await start(source);
      expect(
        File(ready['executable']! as String).uri,
        File('${destination.path}/python.exe').absolute.uri,
      );
      expect(ready['pointerBits'], 64);
      expect(ready['isolated'], 1);
      expect(ready['siteImported'], isFalse);
      expect(ready['noBytecode'], isTrue);
      await source.close();
      expect(Process.killPid(ready['pid']! as int), isFalse);
      expect(await log.readAsLines(), ['stop', 'quit']);
    },
    skip:
        privateRuntime == null
            ? 'Set A2_RADAR_TEST_RUNTIME to the prepared private runtime.'
            : false,
  );

  test(
    'private runtime with missing executable never falls back to PATH',
    () async {
      environment.remove('A2_RADAR_PYTHON');
      await Directory('${bundle.path}/runtime/python').create(recursive: true);
      await expectLater(
        makeSource().open(),
        throwsA(sourceError('python_unavailable')),
      );
      expect(await log.exists(), isFalse);
    },
  );

  test('corrupt private executable never falls back to PATH', () async {
    environment.remove('A2_RADAR_PYTHON');
    await Directory('${bundle.path}/runtime/python').create(recursive: true);
    await File(
      '${bundle.path}/runtime/python/python.exe',
    ).writeAsString('invalid');
    await expectLater(
      makeSource().open(),
      throwsA(sourceError('python_unavailable')),
    );
    expect(await log.exists(), isFalse);
  });

  test(
    'incomplete runtime parent is treated as an installed runtime error',
    () async {
      environment.remove('A2_RADAR_PYTHON');
      await Directory('${bundle.path}/runtime').create();
      await expectLater(
        makeSource().open(),
        throwsA(sourceError('python_unavailable')),
      );
    },
  );

  test(
    'packaged app with a deleted runtime never falls back to PATH',
    () async {
      environment.remove('A2_RADAR_PYTHON');
      final installer = await Directory('${bundle.path}/installer').create();
      await File(
        '${installer.path}/dependencies.lock.json',
      ).writeAsString('{}');
      await expectLater(
        makeSource().open(),
        throwsA(sourceError('python_unavailable')),
      );
      expect(await log.exists(), isFalse);
    },
  );

  test(
    'invalid explicit override is not replaced by a system interpreter',
    () async {
      environment['A2_RADAR_PYTHON'] = '${bundle.path}/missing python.exe';
      await expectLater(
        makeSource().open(),
        throwsA(sourceError('python_unavailable')),
      );
    },
  );

  test(
    'checkout without a runtime retains developer PATH resolution',
    () async {
      environment.remove('A2_RADAR_PYTHON');
      final separator = Platform.isWindows ? ';' : ':';
      environment['PATH'] =
          '${File(pythonExecutable).parent.path}$separator'
          '${environment['PATH'] ?? ''}';
      final source = makeSource();
      final ready = await start(source);
      expect(File(ready['executable']! as String).isAbsolute, isTrue);
      if (Platform.isWindows) expect(ready['pointerBits'], 64);
      await source.close();
      expect(Process.killPid(ready['pid']! as int), isFalse);
    },
  );

  test('missing backend fails before interpreter launch', () async {
    await File('${bundle.path}/backend/radar_service.py').delete();
    await expectLater(
      makeSource().open(),
      throwsA(sourceError('backend_missing')),
    );
  });

  test(
    'close is idempotent and a subsequent open creates a fresh child',
    () async {
      final source = makeSource();
      final first = await start(source);
      await source.close();
      await source.close();
      final second = await start(source);
      expect(second['pid'], isNot(first['pid']));
      expect(Process.killPid(first['pid']! as int), isFalse);
      await source.dispose();
      expect(Process.killPid(second['pid']! as int), isFalse);
      expect(await log.readAsLines(), ['stop', 'quit', 'stop', 'quit']);
      await expectLater(source.open(), throwsA(sourceError('service_closed')));
    },
  );

  test(
    'dispose during startup prevents a service child from being retained',
    () async {
      final source = makeSource();
      final opening = source.open();
      final closing = source.dispose();
      await expectLater(opening, throwsA(sourceError('service_closed')));
      await closing;
      expect(await log.exists(), isFalse);
    },
  );

  test(
    'close during startup cancels that generation before reopening',
    () async {
      final source = makeSource();
      final opening = source.open();
      final closing = source.close();
      await expectLater(opening, throwsA(sourceError('service_closed')));
      await closing;
      expect(await log.exists(), isFalse);
      final current = await start(source);
      await source.close();
      expect(Process.killPid(current['pid']! as int), isFalse);
    },
  );

  test('unexpected child exit is reported and can be reopened', () async {
    final source = makeSource();
    final errors = <Object>[];
    final failure = Completer<Object>();
    final subscription = source.messages.listen(
      (_) {},
      onError: (Object error) {
        errors.add(error);
        if (!failure.isCompleted) failure.complete(error);
      },
    );
    try {
      final first = await start(source);
      await source.send({'command': 'exit'});
      expect(
        await failure.future.timeout(const Duration(seconds: 3)),
        sourceError('service_exited'),
      );
      final second = await start(source);
      expect(second['pid'], isNot(first['pid']));
      await source.close();
      expect(errors, hasLength(1));
    } finally {
      await subscription.cancel();
    }
  });
}
