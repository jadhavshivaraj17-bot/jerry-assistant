import 'dart:convert';

import 'package:flutter/foundation.dart';

const contentKinds = {'pdf', 'docx', 'xlsx', 'txt'};
const relayFileLimit = 52428800;

class StoredFile {
  const StoredFile({
    required this.name,
    required this.kind,
    required this.folder,
    required this.modified,
    required this.size,
    this.path = '',
    this.text,
  });

  final String name;
  final String kind;
  final String folder;
  final DateTime modified;
  final int size;
  final String path;
  final String? text;

  bool get canSend => size <= relayFileLimit;
}

/// Folders stay empty until the person adds one. Content text is kept only for the opted-in folder.
class FileCatalog {
  final folders = <String, bool>{};
  final folderPaths = <String, String>{};
  final files = <StoredFile>[];

  String? grant(String name, {required bool contentSearch, required bool consented, required bool consentRequired}) {
    final label = name.trim();
    if (label.isEmpty || label.contains('/') || label.contains('\\') || label.contains('..')) {
      return 'Name the folder. Nothing was indexed.';
    }
    if (consentRequired && !consented) {
      return 'Allow storage access before JERRY reads a folder. Nothing was indexed.';
    }
    folders[label] = contentSearch;
    if (!contentSearch) {
      files.replaceRange(0, files.length, [
        for (final file in files)
          if (file.folder == label) StoredFile(name: file.name, kind: file.kind, folder: file.folder, modified: file.modified, size: file.size, path: file.path) else file,
      ]);
    }
    return null;
  }

  void index(String folder, List<StoredFile> incoming) {
    if (!folders.containsKey(folder)) {
      return;
    }
    final content = folders[folder] ?? false;
    files.removeWhere((file) => file.folder == folder);
    for (final file in incoming) {
      final kind = file.kind.toLowerCase();
      final text = content && contentKinds.contains(kind) ? file.text : null;
      files.add(
        StoredFile(name: file.name, kind: kind, folder: folder, modified: file.modified, size: file.size, path: file.path, text: text),
      );
    }
  }

  List<StoredFile> search(String kind, String query) {
    final needle = query.trim().toLowerCase();
    final rows = [...files]..sort((a, b) => b.modified.compareTo(a.modified));
    if (kind == 'recent') {
      final matched = needle.isEmpty ? rows : rows.where((file) => file.name.toLowerCase().contains(needle));
      return matched.take(10).toList();
    }
    if (kind == 'type') {
      final wanted = needle.replaceAll('.', '');
      return rows.where((file) => file.kind == wanted).take(20).toList();
    }
    if (kind == 'content') {
      if (needle.isEmpty) {
        return const [];
      }
      return rows.where((file) {
        final allowed = folders[file.folder] == true && contentKinds.contains(file.kind);
        return allowed && (file.text ?? '').toLowerCase().contains(needle);
      }).take(20).toList();
    }
    if (needle.isEmpty) {
      return const [];
    }
    return rows.where((file) => file.name.toLowerCase().contains(needle)).take(20).toList();
  }
}

String describeFiles(List<StoredFile> rows) {
  if (rows.isEmpty) {
    return 'No matching files in the folders you chose.';
  }
  return rows.take(8).map((file) => '${file.name} (${file.kind}) in ${file.folder}').join('; ');
}

/// Text from a common document. Other types stay name-only.
String? extractDocument(String kind, List<int> bytes) {
  final normalized = kind.toLowerCase().replaceAll('.', '');
  if (normalized == 'txt') {
    return utf8.decode(bytes, allowMalformed: true).trim();
  }
  if (normalized == 'pdf') {
    final raw = latin1.decode(bytes, allowInvalid: true);
    final hits = RegExp(r'\((?:\\\)|[^)]){1,200}\)').allMatches(raw).map((match) {
      final inner = match.group(0)!;
      return inner.substring(1, inner.length - 1).replaceAll(r'\)', ')');
    });
    final text = hits.join(' ').trim();
    return text.isEmpty ? null : text;
  }
  if (normalized == 'docx') {
    return _xmlText(_zipEntry(bytes, 'word/document.xml'));
  }
  if (normalized == 'xlsx') {
    return _xmlText(_zipEntry(bytes, 'xl/sharedStrings.xml'));
  }
  return null;
}

String? _xmlText(List<int>? bytes) {
  if (bytes == null) {
    return null;
  }
  final xml = utf8.decode(bytes, allowMalformed: true);
  final text = xml.replaceAll(RegExp(r'<[^>]+>'), ' ').replaceAll(RegExp(r'\s+'), ' ').trim();
  return text.isEmpty ? null : text;
}

List<int>? _zipEntry(List<int> bytes, String name) {
  final data = bytes;
  var offset = 0;
  while (offset + 30 < data.length) {
    if (data[offset] != 0x50 || data[offset + 1] != 0x4b || data[offset + 2] != 0x03 || data[offset + 3] != 0x04) {
      break;
    }
    final method = data[offset + 8] | (data[offset + 9] << 8);
    final compressed = _u32(data, offset + 18);
    final nameLength = data[offset + 26] | (data[offset + 27] << 8);
    final extra = data[offset + 28] | (data[offset + 29] << 8);
    final start = offset + 30 + nameLength + extra;
    final entryName = utf8.decode(data.sublist(offset + 30, offset + 30 + nameLength), allowMalformed: true);
    final end = start + compressed;
    if (end > data.length) {
      return null;
    }
    if (entryName == name) {
      if (method != 0) {
        return null;
      }
      return data.sublist(start, end);
    }
    offset = end;
  }
  return null;
}

int _u32(List<int> data, int offset) {
  return data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16) | (data[offset + 3] << 24);
}

bool storageConsentRequired({required bool web, required TargetPlatform platform}) {
  return !web && platform == TargetPlatform.android;
}
