import 'dart:io';
import 'package:a2_ef_radar/app/position_test_launcher.dart';
import 'package:a2_ef_radar/features/radar/data/radar_process_source.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  const bundled = bool.fromEnvironment('A2_BUNDLED_POSITION');
  if (!Platform.isWindows || !bundled) return;

  test('the Windows package enables its position window by default', () {
    final container = ProviderContainer();
    addTearDown(container.dispose);
    final launcher = container.read(positionTestLauncherProvider);
    expect(launcher, isA<InstalledPositionLauncher>());
    expect(
      configuredPositionWindow(r'C:\Programme é'),
      bundledWindow(r'C:\Programme é'),
    );
  });

  test(
    'the installed reader cannot silently revert to a standalone service',
    () async {
      final folder = await Directory.systemTemp.createTemp('Distance 0.3.1 ');
      addTearDown(() => folder.delete(recursive: true));
      final backend = await Directory('${folder.path}/backend').create();
      await File(
        '${backend.path}/radar_service.py',
      ).writeAsString('raise AssertionError()');
      final source = LocalRadarProcessSource(executableDirectory: folder.path);
      addTearDown(source.dispose);
      await expectLater(
        source.open(),
        throwsA(
          isA<RadarSourceException>().having(
            (e) => e.code,
            'code',
            'backend_missing',
          ),
        ),
      );
    },
  );

  final stage = Platform.environment['A2_POSITION_STAGE'];
  if (stage == null || stage.isEmpty) return;

  test(
    'real bundled reader publishes a shared view without a system Python',
    () async {
      final folder = await Directory.systemTemp.createTemp('Vue isolée ');
      addTearDown(() => folder.delete(recursive: true));
      final snapshot = File('${folder.path}/vue de test.json');
      final source = LocalRadarProcessSource(
        executableDirectory: stage,
        workingDirectory: folder.path,
        positionTestOutputPath: snapshot.path,
        environment: {
          ...Platform.environment,
          'A2_RADAR_PYTHON': r'Z:\nonexistent.exe',
          'PATH': r'C:\Windows\System32;C:\Windows',
        },
      );
      addTearDown(source.dispose);
      final first = source.messages.firstWhere(
        (m) => m['type'] == 'interfaces',
      );
      await source.open();
      await source.send({'command': 'interfaces'});
      await first.timeout(const Duration(seconds: 15));
      expect(await snapshot.exists(), isTrue);
      expect(await snapshot.readAsString(), contains('"schemaVersion":1'));
      await source.close();
      expect(await snapshot.exists(), isFalse);
    },
  );
}
