import 'package:flutter/material.dart';
import 'package:responsive_framework/responsive_framework.dart';

class ResponsiveContentFrame extends StatelessWidget {
  const ResponsiveContentFrame({
    super.key,
    required this.child,
    this.fullWidth = false,
  });
  final Widget child;
  final bool fullWidth;

  @override
  Widget build(BuildContext context) {
    final wide = ResponsiveBreakpoints.of(context).largerThan(MOBILE);
    return SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxWidth: fullWidth ? double.infinity : 680,
          ),
          child: Padding(
            padding: EdgeInsets.fromLTRB(
              wide && !fullWidth ? 24 : 12,
              4,
              wide && !fullWidth ? 24 : 12,
              10,
            ),
            child: child,
          ),
        ),
      ),
    );
  }
}
