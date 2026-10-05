import 'dart:io';

import 'catalog.dart';

final _safeName = RegExp(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$');

Future<List<StoredFile>> scanDirectory(String folder, String path, {required bool contentSearch}) async {
  final root = Directory(path);
  if (!root.existsSync()) {
    return const [];
  }
  final found = <StoredFile>[];
  await for (final entity in root.list(recursive: true, followLinks: false)) {
    if (found.length >= 400) {
      break;
    }
    if (entity is! File) {
      continue;
    }
    final name = entity.uri.pathSegments.isEmpty ? '' : entity.uri.pathSegments.last;
    if (name.startsWith('.') || !_safeName.hasMatch(name)) {
      continue;
    }
    final dot = name.lastIndexOf('.');
    final kind = dot <= 0 ? 'file' : name.substring(dot + 1).toLowerCase();
    if (!RegExp(r'^[a-z0-9]{1,8}$').hasMatch(kind)) {
      continue;
    }
    final stat = await entity.stat();
    String? text;
    if (contentSearch && contentKinds.contains(kind) && stat.size <= 2000000) {
      text = extractDocument(kind, await entity.readAsBytes());
    }
    found.add(
      StoredFile(
        name: name,
        kind: kind,
        folder: folder,
        modified: stat.modified,
        size: stat.size,
        path: entity.path,
        text: text,
      ),
    );
  }
  return found;
}

Future<List<int>?> readFileBytes(String path) async {
  final file = File(path);
  if (!file.existsSync()) {
    return null;
  }
  final length = await file.length();
  if (length > relayFileLimit) {
    return null;
  }
  return file.readAsBytes();
}

Future<bool> createDirectory(String parent, String name) async {
  if (parent.trim().isEmpty || !_safeName.hasMatch(name)) {
    return false;
  }
  final created = Directory('$parent${Platform.pathSeparator}$name');
  if (created.existsSync()) {
    return true;
  }
  await created.create(recursive: false);
  return created.existsSync();
}

Future<String?> placeFile(String from, String folderPath, String fileName) async {
  if (!_safeName.hasMatch(fileName)) {
    return null;
  }
  final target = '$folderPath${Platform.pathSeparator}$fileName';
  final source = File(from);
  if (!source.existsSync()) {
    return null;
  }
  await source.rename(target);
  return target;
}

Future<String> reportRunning() async {
  try {
    if (Platform.isWindows) {
      final result = await Process.run('powershell', [
        '-NoProfile',
        '-Command',
        'Get-Process | Select-Object -First 12 -ExpandProperty ProcessName',
      ]);
      return _clip(result.stdout);
    }
    final result = await Process.run('ps', ['-axo', 'comm']);
    return _clip(result.stdout);
  } catch (_) {
    return 'The laptop did not list processes.';
  }
}

Future<String> reportBattery() async {
  try {
    if (Platform.isMacOS) {
      final result = await Process.run('pmset', ['-g', 'batt']);
      return _clip(result.stdout);
    }
    if (Platform.isWindows) {
      final result = await Process.run('powershell', [
        '-NoProfile',
        '-Command',
        '(Get-CimInstance Win32_Battery).EstimatedChargeRemaining',
      ]);
      return _clip(result.stdout);
    }
    final root = Directory('/sys/class/power_supply');
    if (!root.existsSync()) {
      return 'Battery status is not available on this session.';
    }
    final lines = <String>[];
    await for (final entry in root.list()) {
      final capacity = File('${entry.path}/capacity');
      if (capacity.existsSync()) {
        lines.add('${entry.uri.pathSegments.where((part) => part.isNotEmpty).last} ${capacity.readAsStringSync().trim()}%');
      }
    }
    return lines.isEmpty ? 'Battery status is not available on this session.' : _clip(lines.join('; '));
  } catch (_) {
    return 'Battery status is not available on this session.';
  }
}

Future<List<int>?> captureScreenshot() async {
  final file = File('${Directory.systemTemp.path}${Platform.pathSeparator}jerry-screen.png');
  if (file.existsSync()) {
    await file.delete();
  }
  try {
    int code = 1;
    if (Platform.isMacOS) {
      code = (await Process.run('screencapture', ['-x', file.path])).exitCode;
    } else if (Platform.isLinux) {
      code = (await Process.run('gnome-screenshot', ['-f', file.path])).exitCode;
      if (code != 0) {
        code = (await Process.run('import', ['-window', 'root', file.path])).exitCode;
      }
    } else if (Platform.isWindows) {
      code = (await Process.run('powershell', ['-NoProfile', '-Command', _windowsShot(file.path)])).exitCode;
    }
    if (code != 0 || !file.existsSync()) {
      return null;
    }
    final bytes = await file.readAsBytes();
    if (bytes.isEmpty || bytes.length > relayFileLimit) {
      return null;
    }
    return bytes;
  } catch (_) {
    return null;
  }
}

String _clip(Object? value) {
  final text = '$value'.replaceAll(RegExp(r'\s+'), ' ').trim();
  if (text.isEmpty) {
    return 'The laptop answered.';
  }
  return text.length <= 400 ? text : text.substring(0, 400);
}

String _windowsShot(String path) {
  final escaped = path.replaceAll("'", "''");
  return '''
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
\$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
\$bitmap = New-Object System.Drawing.Bitmap \$bounds.Width, \$bounds.Height
\$graphics = [System.Drawing.Graphics]::FromImage(\$bitmap)
\$graphics.CopyFromScreen(\$bounds.Location, [System.Drawing.Point]::Empty, \$bounds.Size)
\$bitmap.Save('$escaped')
''';
}
