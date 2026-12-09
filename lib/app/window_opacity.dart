import 'package:flutter/foundation.dart';
import 'package:window_manager/window_manager.dart';

// Session-only window presentation; independent of capture/player state.
final radarWindowOpacity = WindowOpacity();

class WindowOpacity extends ChangeNotifier {
  static const defaultValue = 0.7;
  static const minimum = 0.3;
  static const maximum = 1.0;
  static const divisions = 14;

  double _value = defaultValue;
  double _applied = defaultValue;
  bool _applying = false;
  bool _failed = false;

  double get value => _value;
  bool get failed => _failed;

  Future<void> initialize() async {
    // Same native operation and value as the original fixed-opacity window.
    await windowManager.setOpacity(defaultValue);
    _value = _applied = defaultValue;
    _failed = false;
    notifyListeners();
  }

  Future<void> setOpacity(double value) async {
    if (!value.isFinite) return;
    _value = value.clamp(minimum, maximum);
    _failed = false;
    notifyListeners();
    if (_applying) return;
    _applying = true;
    try {
      // One native call at a time; rapid input replaces the pending value.
      while (_applied != _value) {
        final next = _value;
        await windowManager.setOpacity(next);
        _applied = next;
      }
    } on Exception {
      _value = _applied;
      _failed = true;
    } finally {
      _applying = false;
      notifyListeners();
    }
  }
}
