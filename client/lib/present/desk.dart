import 'dart:io';
import 'dart:math';

import 'package:flutter/material.dart';

import '../security/guards.dart';
import '../theme.dart';

class DisplayPlan {
  const DisplayPlan({
    required this.mode,
    required this.command,
    required this.speech,
    this.wireless = false,
    this.needsConfirmation = true,
  });

  final String mode;
  final String command;
  final String speech;
  final bool wireless;
  final bool needsConfirmation;
}

/// Wired displays use DisplaySwitch. Wireless opens the cast panel and waits.
DisplayPlan? planDisplay(String text) {
  final lower = text.toLowerCase();
  if (lower.contains('second screen only') || lower.contains('tv only') || lower.contains('external only')) {
    return const DisplayPlan(
      mode: 'external',
      command: 'DisplaySwitch.exe /external',
      speech: 'I can show the second screen only. Nothing changes until you confirm.',
    );
  }
  if (lower.contains('duplicate') || lower.contains('mirror') || lower.contains('clone')) {
    return const DisplayPlan(
      mode: 'clone',
      command: 'DisplaySwitch.exe /clone',
      speech: 'I can duplicate the screen. Nothing changes until you confirm.',
    );
  }
  if (lower.contains('disconnect') || lower.contains('laptop only') || lower.contains('pc screen only')) {
    return const DisplayPlan(
      mode: 'internal',
      command: 'DisplaySwitch.exe /internal',
      speech: 'I can disconnect the other screen. Nothing changes until you confirm.',
    );
  }
  if (lower.contains('miracast') || lower.contains('wireless') || lower.contains('cast')) {
    return const DisplayPlan(
      mode: 'cast',
      command: 'Win+K ms-settings-connectabledevices:devicediscovery',
      speech: 'I will open the cast panel with Win+K. I will not select the TV until you confirm.',
      wireless: true,
    );
  }
  if (lower.contains('extend') || lower.contains('connect')) {
    return const DisplayPlan(
      mode: 'extend',
      command: 'DisplaySwitch.exe /extend',
      speech: 'I can extend the laptop onto the other screen. Nothing changes until you confirm.',
    );
  }
  return null;
}

class FileHit {
  const FileHit({required this.path, required this.name, required this.score});

  final String path;
  final String name;
  final int score;
}

class OpenPlan {
  const OpenPlan({
    required this.path,
    required this.kind,
    required this.command,
    required this.speech,
    this.keys = '',
    this.needsConfirmation = true,
    this.refused = false,
  });

  final String path;
  final String kind;
  final String command;
  final String keys;
  final String speech;
  final bool needsConfirmation;
  final bool refused;
}

class NameIndex {
  NameIndex({List<String> excluded = const []}) : excluded = List<String>.from(excluded);

  final List<String> excluded;
  final Map<String, DateTime> seen = {};

  void update(Directory root) {
    if (!root.existsSync()) {
      return;
    }
    for (final entity in root.listSync(recursive: true, followLinks: false)) {
      if (entity is! File) {
        continue;
      }
      final modified = entity.lastModifiedSync();
      if (seen[entity.path] == modified) {
        continue;
      }
      seen[entity.path] = modified;
    }
  }

  List<FileHit> query(String text, {int limit = 5}) {
    return searchFiles(text, seen.keys.toList(), excluded: excluded, limit: limit);
  }
}

List<FileHit> searchFiles(String query, List<String> paths, {List<String> excluded = const [], int limit = 5}) {
  final hits = <FileHit>[];
  for (final path in paths) {
    if (_blockedPath(path, excluded)) {
      continue;
    }
    final name = path.split(RegExp(r'[\\/]')).last;
    final score = _fuzzy(query, name);
    if (score <= 0) {
      continue;
    }
    hits.add(FileHit(path: path, name: name, score: score));
  }
  hits.sort((a, b) => b.score.compareTo(a.score));
  if (hits.length > 1 && hits[1].score == hits.first.score) {
    return hits.where((hit) => hit.score == hits.first.score).take(3).toList();
  }
  return hits.take(limit).toList();
}

/// Windows Search and Everything are optional. The name index is the fallback.
class IndexQuery {
  const IndexQuery({required this.systemIndex, required this.everything});

  final String systemIndex;
  final String everything;
}

typedef DeskLaunch = Future<int> Function(String command);

Future<int> runDeskCommand(String command) async {
  if (!Platform.isWindows || command.trim().isEmpty) {
    return 1;
  }
  final result = await Process.run('cmd', ['/c', command]);
  return result.exitCode;
}

/// Runs the planned command only after the owner confirms.
Future<bool> dispatchConfirmed(OpenPlan plan, {required bool confirmed, DeskLaunch? launch}) async {
  if (!confirmed || plan.refused || plan.command.isEmpty) {
    return false;
  }
  final code = await (launch ?? runDeskCommand)(plan.command);
  return code == 0;
}

IndexQuery windowsIndexQuery(String query, String drive) {
  final safe = query.replaceAll("'", '');
  final root = drive.endsWith(':') ? drive : drive;
  return IndexQuery(
    systemIndex: "SELECT System.ItemPathDisplay FROM SystemIndex WHERE SCOPE='file:$root' AND System.FileName LIKE '%$safe%'",
    everything: 'es.exe $safe $root',
  );
}

OpenPlan planOpen(String path, {List<String> excluded = const []}) {
  if (_blockedPath(path, excluded)) {
    return OpenPlan(
      path: path,
      kind: 'refused',
      command: '',
      speech: financialRefusalSpeech,
      needsConfirmation: false,
      refused: true,
    );
  }
  final name = path.split(RegExp(r'[\\/]')).last;
  final lower = name.toLowerCase();
  if (lower.endsWith('.xlsx') || lower.endsWith('.xls')) {
    return OpenPlan(
      path: path,
      kind: 'sheet',
      command: 'cmd /c start "" /MAX excel "$path"',
      keys: 'ctrl+shift+f1',
      speech: 'Excel has no full screen. I will maximize $name and hide the ribbon after you confirm.',
    );
  }
  if (lower.endsWith('.pdf')) {
    return OpenPlan(
      path: path,
      kind: 'pdf',
      command: 'cmd /c start "" /MAX "$path"',
      keys: 'f11',
      speech: 'I can open $name and send F11 for full screen. Nothing opens until you confirm.',
    );
  }
  if (lower.endsWith('.pptx') || lower.endsWith('.ppt')) {
    return OpenPlan(
      path: path,
      kind: 'slideshow',
      command: 'powerpnt.exe /s "$path"',
      speech: 'I can start the slideshow for $name. Nothing opens until you confirm.',
    );
  }
  return OpenPlan(
    path: path,
    kind: 'file',
    command: 'cmd /c start "" "$path"',
    speech: 'I can open $name. Nothing opens until you confirm.',
  );
}

PageCue? planPage(String text) {
  final lower = text.toLowerCase().trim();
  if (RegExp(r'^(?:please )?next slide$').hasMatch(lower)) {
    return const PageCue(speech: 'Next slide.', key: 'right');
  }
  if (RegExp(r'^(?:please )?previous slide$').hasMatch(lower)) {
    return const PageCue(speech: 'Previous slide.', key: 'left');
  }
  if (RegExp(r'^(?:please )?zoom in$').hasMatch(lower)) {
    return const PageCue(speech: 'Zooming in.', key: 'ctrl+=');
  }
  if (RegExp(r'^(?:please )?zoom out$').hasMatch(lower)) {
    return const PageCue(speech: 'Zooming out.', key: 'ctrl+-');
  }
  return null;
}

class PageCue {
  const PageCue({required this.speech, required this.key});

  final String speech;
  final String key;
}

const _financialParts = {'payroll', 'payslip', 'payslips', 'salary', 'wages', 'banking', 'bank', 'statement', 'statements'};

bool _blockedPath(String path, List<String> excluded) {
  if (financialRefusal(path) != null) {
    return true;
  }
  final names = {..._financialParts, ...excluded.map((name) => name.toLowerCase())};
  final parts = path.split(RegExp(r'[\\/]')).map((part) => part.toLowerCase());
  for (final part in parts) {
    final stem = part.replaceAll(RegExp(r'\.[a-z0-9]+$'), '');
    if (names.contains(part) || names.contains(stem)) {
      return true;
    }
  }
  return false;
}

int _fuzzy(String query, String name) {
  final compactQuery = query.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]'), '');
  final stem = name.toLowerCase().replaceAll(RegExp(r'\.[a-z0-9]+$'), '');
  final compactName = stem.replaceAll(RegExp(r'[^a-z0-9]'), '');
  if (compactQuery.isEmpty || compactName.isEmpty) {
    return 0;
  }
  if (compactName.contains(compactQuery)) {
    return 100;
  }
  final tokens = query.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((token) => token.length > 1);
  var score = 0;
  for (final token in tokens) {
    if (compactName.contains(token)) {
      score += 40;
    } else if (_windowNear(token, compactName)) {
      score += 28;
    }
  }
  return score;
}

bool _windowNear(String token, String hay) {
  final limit = token.length >= 6 ? 2 : 1;
  if (hay.length < token.length) {
    return _edit(token, hay) <= limit;
  }
  for (var i = 0; i + token.length <= hay.length; i++) {
    if (_edit(token, hay.substring(i, i + token.length)) <= limit) {
      return true;
    }
  }
  return false;
}

int _edit(String left, String right) {
  var previous = List<int>.generate(right.length + 1, (index) => index);
  for (var i = 0; i < left.length; i++) {
    final next = List<int>.filled(right.length + 1, 0);
    next[0] = i + 1;
    for (var j = 0; j < right.length; j++) {
      final cost = left[i] == right[j] ? 0 : 1;
      next[j + 1] = min(min(next[j] + 1, previous[j + 1] + 1), previous[j] + cost);
    }
    previous = next;
  }
  return previous.last;
}

class DeskScreen extends StatelessWidget {
  const DeskScreen({
    super.key,
    required this.phase,
    this.matches = const [],
    this.notes = false,
    this.travel = '',
    this.draft = '',
  });

  final String phase;
  final List<String> matches;
  final bool notes;
  final String travel;
  final String draft;

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: jerryHudTheme,
      child: Scaffold(
        appBar: AppBar(title: const Text('DESK')),
        body: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(phase, key: const Key('voice-phase')),
            if (notes)
              const Text('Jerry is taking notes', key: Key('notes-indicator')),
            for (final match in matches) Text(match, key: Key('match-$match')),
            if (travel.isNotEmpty) Text(travel, key: const Key('travel-stop')),
            if (draft.isNotEmpty) Text(draft, key: const Key('mail-draft')),
          ],
        ),
      ),
    );
  }
}
