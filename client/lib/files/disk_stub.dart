import 'catalog.dart';

Future<List<StoredFile>> scanDirectory(String folder, String path, {required bool contentSearch}) async => const [];

Future<List<int>?> readFileBytes(String path) async => null;

Future<bool> createDirectory(String parent, String name) async => false;

Future<String?> placeFile(String from, String folderPath, String fileName) async => null;

Future<String> reportRunning() async => 'The laptop did not list processes.';

Future<String> reportBattery() async => 'Battery status is not available on this session.';

Future<List<int>?> captureScreenshot() async => null;
