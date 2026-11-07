import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'adam/adam_face_engine.dart';
import 'screens/adam_screen.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      systemNavigationBarColor: Colors.transparent,
    ),
  );

  // Khóa màn hình nằm ngang (Landscape) và kích hoạt chế độ Toàn màn hình Immersive Sticky cho Android Tablet
  await SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
  await SystemChrome.setPreferredOrientations([
    DeviceOrientation.landscapeLeft,
    DeviceOrientation.landscapeRight,
  ]);

  runApp(const AdamRobotApp());
}

class AdamRobotApp extends StatefulWidget {
  const AdamRobotApp({super.key});

  @override
  State<AdamRobotApp> createState() => _AdamRobotAppState();
}

class _AdamRobotAppState extends State<AdamRobotApp> {
  late final AdamFaceEngine _engine;

  @override
  void initState() {
    super.initState();
    _engine = AdamFaceEngine();
  }

  @override
  void dispose() {
    _engine.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ADAM - Smart Robot Service',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark().copyWith(
        scaffoldBackgroundColor: const Color(0xFF000000),
      ),
      home: AdamScreen(engine: _engine),
    );
  }
}
