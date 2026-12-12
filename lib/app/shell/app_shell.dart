import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:window_manager/window_manager.dart';

import '../../features/radar/presentation/controllers/radar_controller.dart';
import '../../l10n/generated/app_localizations.dart';

class AppShell extends ConsumerStatefulWidget {
  const AppShell({super.key, required this.child, this.manageWindow = false});
  final Widget child;
  final bool manageWindow;

  @override
  ConsumerState<AppShell> createState() => _AppShellState();
}

class _AppShellState extends ConsumerState<AppShell> with WindowListener {
  bool _closing = false;
  bool? _isMaximized;
  bool get _controlsWindow => widget.manageWindow && Platform.isWindows;

  @override
  void initState() {
    super.initState();
    if (_controlsWindow) {
      windowManager.addListener(this);
      unawaited(_readInitialWindowState());
    }
  }

  Future<void> _readInitialWindowState() async {
    try {
      final maximized = await windowManager.isMaximized();
      // A newer native event takes precedence over this initial response.
      if (mounted && _isMaximized == null) {
        setState(() => _isMaximized = maximized);
      }
    } on Exception {
      // Native events can still update the caption if the initial query fails.
    }
  }

  @override
  void onWindowMaximize() {
    if (mounted) {
      setState(() => _isMaximized = true);
    }
  }

  @override
  void onWindowUnmaximize() {
    if (mounted) {
      setState(() => _isMaximized = false);
    }
  }

  @override
  void onWindowClose() => unawaited(_closeWindow());

  Future<void> _closeWindow() async {
    if (_closing) return;
    _closing = true;
    try {
      await ref.read(radarRepositoryProvider).shutdown();
    } finally {
      await windowManager.destroy();
    }
  }

  @override
  void dispose() {
    if (_controlsWindow) windowManager.removeListener(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(radarControllerProvider);
    final title = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Image.asset(
          'assets/branding/logo.png',
          key: const ValueKey('app-logo'),
          width: 18,
          height: 18,
          fit: BoxFit.contain,
          filterQuality: FilterQuality.high,
          excludeFromSemantics: true,
        ),
        const SizedBox(width: 6),
        Flexible(
          child: Tooltip(
            message: l10n.appTitle,
            excludeFromSemantics: true,
            child: Text(
              l10n.appTitle,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style:
                  _controlsWindow
                      ? Theme.of(context).textTheme.bodySmall?.copyWith(
                        fontSize: 14,
                        height: 1,
                        color: Theme.of(context).colorScheme.onSurface,
                      )
                      : null,
            ),
          ),
        ),
      ],
    );
    final networkMenu = SizedBox(
      width: kWindowCaptionHeight,
      height: kWindowCaptionHeight,
      child: PopupMenuButton<String>(
        key: const ValueKey('network-menu'),
        icon: const Icon(Icons.tune),
        iconSize: 18,
        padding: EdgeInsets.zero,
        style: IconButton.styleFrom(
          padding: EdgeInsets.zero,
          minimumSize: const Size.square(kWindowCaptionHeight),
          maximumSize: const Size.square(kWindowCaptionHeight),
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        ),
        position: PopupMenuPosition.under,
        tooltip: l10n.networkAdapter,
        enabled: !state.busy && !state.captureRequested,
        initialValue: state.selectedAdapterId ?? '__auto__',
        onSelected:
            (id) => ref
                .read(radarControllerProvider.notifier)
                .selectAdapter(id == '__auto__' ? null : id),
        itemBuilder:
            (context) => [
              CheckedPopupMenuItem<String>(
                key: const ValueKey('network-adapter-auto'),
                value: '__auto__',
                checked: state.selectedAdapterId == null,
                child: Text(l10n.networkAuto),
              ),
              if (state.adapters.isEmpty)
                PopupMenuItem<String>(
                  enabled: false,
                  child: Text(l10n.noAdapters),
                )
              else
                for (final adapter in state.adapters)
                  CheckedPopupMenuItem<String>(
                    key: ValueKey('network-adapter-${adapter.id}'),
                    value: adapter.id,
                    checked: adapter.id == state.selectedAdapterId,
                    child: Tooltip(
                      message: adapter.name,
                      child: Text(
                        adapter.name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ),
            ],
      ),
    );
    return Scaffold(
      appBar:
          _controlsWindow
              ? PreferredSize(
                preferredSize: const Size.fromHeight(kWindowCaptionHeight),
                child: Material(
                  color: Theme.of(context).colorScheme.surface,
                  child: SizedBox(
                    key: const ValueKey('window-caption-bar'),
                    height: kWindowCaptionHeight,
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Expanded(
                          child: DragToMoveArea(
                            key: const ValueKey('window-title-drag-area'),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                              ),
                              child: Align(
                                alignment: Alignment.centerLeft,
                                child: title,
                              ),
                            ),
                          ),
                        ),
                        networkMenu,
                        WindowCaptionButton.minimize(
                          key: const ValueKey('window-minimize'),
                          brightness: Brightness.dark,
                          onPressed: () async {
                            if (await windowManager.isMinimized()) {
                              await windowManager.restore();
                            } else {
                              await windowManager.minimize();
                            }
                          },
                        ),
                        if (_isMaximized == true)
                          WindowCaptionButton.unmaximize(
                            key: const ValueKey('window-unmaximize'),
                            brightness: Brightness.dark,
                            onPressed: windowManager.unmaximize,
                          )
                        else
                          WindowCaptionButton.maximize(
                            key: const ValueKey('window-maximize'),
                            brightness: Brightness.dark,
                            onPressed: windowManager.maximize,
                          ),
                        WindowCaptionButton.close(
                          key: const ValueKey('window-close'),
                          brightness: Brightness.dark,
                          onPressed: windowManager.close,
                        ),
                      ],
                    ),
                  ),
                ),
              )
              : AppBar(title: title, actions: [networkMenu]),
      body: widget.child,
    );
  }
}
