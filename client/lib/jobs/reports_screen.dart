import 'package:desktop_drop/desktop_drop.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../theme.dart';

class ReportJobs {
  const ReportJobs({
    required this.list,
    required this.importPack,
    required this.build,
    required this.open,
    this.pickPack,
    this.pickFiles,
  });

  final Future<List<ReportJob>> Function() list;
  final Future<String> Function(String path) importPack;
  final Future<Map<String, dynamic>?> Function(String name, List<String> files, {bool preview, bool confirmed}) build;
  final Future<void> Function(String path) open;
  final Future<String?> Function()? pickPack;
  final Future<List<String>> Function()? pickFiles;
}

ReportJob reportJobFrom(Map<String, dynamic> json) {
  final history = json['history'];
  return ReportJob(
    name: '${json['name'] ?? ''}',
    nextDue: '${json['next_due'] ?? ''}',
    lastSummary: '${json['last_summary'] ?? ''}',
    history: history is List ? [for (final item in history) '$item'] : const [],
  );
}

class ReportJob {
  const ReportJob({
    required this.name,
    required this.nextDue,
    required this.lastSummary,
    required this.history,
  });

  final String name;
  final String nextDue;
  final String lastSummary;
  final List<String> history;
}

/// Weekly Reports. Files stay on this machine. Nothing is emailed.
class WeeklyReportsScreen extends StatefulWidget {
  const WeeklyReportsScreen({
    super.key,
    required this.jobs,
    required this.onHome,
    this.onBuild,
    this.onOpen,
    this.onImport,
    this.onUpload,
  });

  final List<ReportJob> jobs;
  final VoidCallback onHome;
  final Future<Map<String, dynamic>?> Function(ReportJob job, List<String> files, {bool preview, bool confirmed})? onBuild;
  final void Function(String path)? onOpen;
  final Future<String?> Function()? onImport;
  final Future<List<String>> Function(ReportJob job)? onUpload;

  @override
  State<WeeklyReportsScreen> createState() => _WeeklyReportsScreenState();
}

class _WeeklyReportsScreenState extends State<WeeklyReportsScreen> {
  final _uploads = <String, List<String>>{};
  String? _status;

  @override
  Widget build(BuildContext context) {
    final text = jerryHudTheme.textTheme;
    return Scaffold(
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 720),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 28),
              children: [
                Row(
                  children: [
                    Text('JERRY', style: text.titleLarge?.copyWith(letterSpacing: 1.4, fontWeight: FontWeight.w700)),
                    const Spacer(),
                    _Tab(label: 'Home', selected: false, onTap: widget.onHome),
                    const SizedBox(width: 8),
                    const _Tab(label: 'Weekly Reports', selected: true, onTap: null),
                  ],
                ),
                const SizedBox(height: 16),
                Text('WEEKLY REPORTS', style: text.titleMedium?.copyWith(color: JerryHud.cyan, letterSpacing: 1.6)),
                const SizedBox(height: 8),
                Text('Jerry saves each version on this machine. He does not email it.', style: text.bodyMedium),
                const SizedBox(height: 12),
                OutlinedButton(
                  key: const Key('import-job-pack'),
                  onPressed: widget.onImport == null
                      ? null
                      : () async {
                          final message = await widget.onImport!.call();
                          if (!mounted || message == null || message.isEmpty) {
                            return;
                          }
                          setState(() => _status = message);
                        },
                  child: const Text('Import job pack'),
                ),
                if (_status != null) ...[const SizedBox(height: 8), Text(_status!, key: const Key('reports-status'))],
                const SizedBox(height: 12),
                if (widget.jobs.isEmpty)
                  Text('No jobs yet. Say “new job” or import a jobs-pack.json file.', style: text.bodyLarge)
                else
                  for (final job in widget.jobs) _card(text, job),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _build(ReportJob job, List<String> files) async {
    final preview = await widget.onBuild?.call(job, files, preview: true, confirmed: false);
    if (!mounted) {
      return;
    }
    final diff = preview?['diff'];
    final changes = diff is List ? diff.whereType<Map>().toList() : const <Map>[];
    if (changes.isNotEmpty) {
      final accepted = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Review the deck edits'),
          content: SizedBox(
            width: 420,
            child: ListView(
              shrinkWrap: true,
              children: [
                for (final change in changes)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(
                      'Slide ${change['slide']}: ${change['old']} → ${change['new']}'
                      '${change['from_tracker'] == false ? ' (percent is not from the tracker)' : ''}',
                      key: Key('deck-diff-${change['slide']}'),
                    ),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            FilledButton(key: const Key('deck-confirm'), onPressed: () => Navigator.pop(context, true), child: const Text('Confirm')),
          ],
        ),
      );
      if (accepted != true || !mounted) {
        setState(() => _status = 'Not saved.');
        return;
      }
      await widget.onBuild?.call(job, files, preview: false, confirmed: true);
    }
    if (mounted) {
      setState(() => _status = 'Built ${job.name}. The file stays here.');
    }
  }

  Widget _card(TextTheme text, ReportJob job) {
    final files = _uploads[job.name] ?? const <String>[];
    return Container(
      key: Key('job-card-${job.name}'),
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: JerryHud.panel,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: JerryHud.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(job.name, style: text.titleMedium?.copyWith(color: JerryHud.cyan)),
          const SizedBox(height: 4),
          Text('Next due ${job.nextDue}', key: Key('job-due-${job.name}')),
          const SizedBox(height: 4),
          Text(job.lastSummary.isEmpty ? 'No report yet.' : 'Last report: ${job.lastSummary}'),
          const SizedBox(height: 10),
          _UploadWell(
            files: files,
            jobName: job.name,
            onPick: () async {
              final picked = widget.onUpload != null ? await widget.onUpload!(job) : await _pickReportFiles();
              if (!mounted || picked.isEmpty) {
                return;
              }
              setState(() => _uploads[job.name] = picked);
            },
            onDrop: (paths) {
              setState(() => _uploads[job.name] = paths);
            },
          ),
          const SizedBox(height: 8),
          FilledButton(
            key: Key('job-build-${job.name}'),
            onPressed: () => _build(job, files),
            child: const Text("Build this week's report"),
          ),
          if (job.history.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text('History', style: text.labelLarge),
            for (final path in job.history)
              TextButton(
                key: Key('job-open-$path'),
                onPressed: () => widget.onOpen?.call(path),
                child: Text(path),
              ),
          ],
        ],
      ),
    );
  }
}

Future<List<String>> _pickReportFiles() async {
  final picked = await FilePicker.pickFiles(
    type: FileType.custom,
    allowedExtensions: const ['xlsx', 'xls', 'xer', 'csv', 'pdf', 'docx', 'png', 'jpg', 'jpeg'],
  );
  return [for (final file in picked) if (file.path != null) file.path!];
}

class _UploadWell extends StatelessWidget {
  const _UploadWell({required this.files, required this.jobName, required this.onPick, required this.onDrop});

  final List<String> files;
  final String jobName;
  final Future<void> Function() onPick;
  final ValueChanged<List<String>> onDrop;

  @override
  Widget build(BuildContext context) {
    final tile = Material(
      color: Colors.transparent,
      child: ListTile(
        key: Key('job-upload-$jobName'),
        title: const Text('Upload this week'),
        subtitle: Text(files.isEmpty ? 'Drop XLSX, XER, CSV, PDF, DOCX, or images. On a phone, choose files.' : files.join(', ')),
        trailing: const Icon(Icons.upload_file, color: JerryHud.cyan),
        onTap: onPick,
      ),
    );
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.windows) {
      return tile;
    }
    return DropTarget(
      onDragDone: (detail) => onDrop([for (final file in detail.files) file.path]),
      child: tile,
    );
  }
}

class _Tab extends StatelessWidget {
  const _Tab({required this.label, required this.selected, required this.onTap});

  final String label;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return TextButton(
      key: Key('tab-${label.toLowerCase().replaceAll(' ', '-')}'),
      onPressed: onTap,
      child: Text(
        label,
        style: TextStyle(color: selected ? JerryHud.cyan : JerryHud.mute, letterSpacing: 0.6),
      ),
    );
  }
}
