import 'package:flutter/material.dart';
import 'camera_screen.dart';

void main() {
  runApp(const ProgressiveApp());
}

class ProgressiveApp extends StatelessWidget {
  const ProgressiveApp({super.key});

  @override
  Widget build(BuildContext context) {
    return const MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        body: Center(
          child: Text(
            "Progressive Lens Overlay App",
            style: TextStyle(fontSize: 22),
          ),
        ),
      ),
    );
  }
}
