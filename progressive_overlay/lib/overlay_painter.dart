import 'package:flutter/material.dart';

class OverlayPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = Colors.red
      ..strokeWidth = 2
      ..style = PaintingStyle.stroke;

    final center = Offset(size.width / 2, size.height / 2);

    // Cross
    canvas.drawLine(center.translate(-10, 0), center.translate(10, 0), paint);
    canvas.drawLine(center.translate(0, -10), center.translate(0, 10), paint);

    // Circle
    canvas.drawCircle(center.translate(0, 80), 20, paint);
  }

  @override
  bool shouldRepaint(CustomPainter oldDelegate) => false;
}
