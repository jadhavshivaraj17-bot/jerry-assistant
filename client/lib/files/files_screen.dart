import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import 'catalog.dart';
import 'disk.dart';

class FilesScreen extends StatefulWidget {
  const FilesScreen({super.key, required this.api, required this.session, required this.catalog, this.consentRequired});

  final JerryApi api;
  final AccountSession session;
  final FileCatalog catalog;
  final bool? consentRequired;

  @override
  State<FilesScreen> createState() => _FilesScreenState();
}

class _FilesScreenState extends State<FilesScreen> {
  final _folder = TextEditingController();
  final _path = TextEditingController();
  final _query = TextEditingController();
  var _content = false;
  var _consent = false;
  var _kind = 'name';
  String? _status;
  String? _error;
  List<StoredFile> _hits = const [];

  bool get _needsConsent => widget.consentRequired ?? storageConsentRequired(web: kIsWeb, platform: defaultTargetPlatform);

  @override
  void dispose() {
    _folder.dispose();
    _path.dispose();
    _query.dispose();
    super.dispose();
  }

  Future<void> _addFolder() async {
    final message = widget.catalog.grant(_folder.text, contentSearch: _content, consented: _consent, consentRequired: _needsConsent);
    if (message != null) {
      setState(() => _error = message);
      return;
    }
    try {
      final label = _folder.text.trim();
      await widget.api.grantFolder(
        widget.session,
        name: label,
        contentSearch: _content,
        consented: _needsConsent ? _consent : true,
      );
      final location = _path.text.trim();
      if (location.isNotEmpty) {
        widget.catalog.folderPaths[label] = location;
        final rows = await scanDirectory(label, location, contentSearch: _content);
        widget.catalog.index(label, rows);
        await widget.api.publishFiles(
          widget.session,
          folder: label,
          entries: [
            for (final row in rows)
              {
                'name': row.name,
                'kind': row.kind,
                'modified': row.modified.toUtc().toIso8601String(),
                'size_bytes': row.size,
                'excerpt': ?row.text,
              },
          ],
        );
      }
      setState(() {
        _error = null;
        _status = _content
            ? 'JERRY can search names and the text of PDF, Word, Excel, and text files in ${_folder.text.trim()}.'
            : '${_folder.text.trim()} is included by name. Content search stays off.';
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  void _search() {
    final hits = widget.catalog.search(_kind, _query.text);
    setState(() {
      _hits = hits;
      _error = null;
      _status = describeFiles(hits);
    });
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Files')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: ListView(
              key: const Key('files-list'),
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              children: [
                Text(
                  'JERRY does not read a folder until you add it. Content search of PDF, Word, Excel, and text files stays off until you turn it on for that folder.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 12),
                if (widget.catalog.folders.isEmpty) Text('No folders yet.', key: const Key('files-empty'), style: text.bodyLarge),
                for (final entry in widget.catalog.folders.entries)
                  Text('${entry.key}${entry.value ? ' · content search on' : ' · names only'}'),
                if (_error != null) Text(_error!, key: const Key('files-error'), style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                if (_status != null) Text(_status!, key: const Key('files-status'), style: text.bodyLarge),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('folder-name'),
                  controller: _folder,
                  decoration: const InputDecoration(labelText: 'Folder name', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('folder-path'),
                  controller: _path,
                  decoration: const InputDecoration(
                    labelText: 'Folder location',
                    hintText: 'Optional path on this device',
                    border: OutlineInputBorder(),
                  ),
                ),
                SwitchListTile(
                  key: const Key('content-search'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Search inside documents'),
                  subtitle: const Text('Off until you turn this on. Only PDF, DOCX, XLSX, and TXT.'),
                  value: _content,
                  onChanged: (value) => setState(() => _content = value),
                ),
                if (_needsConsent)
                  SwitchListTile(
                    key: const Key('storage-consent'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Allow storage access'),
                    subtitle: const Text('Android does not open your files until you allow it. This starts off.'),
                    value: _consent,
                    onChanged: (value) => setState(() => _consent = value),
                  ),
                const SizedBox(height: 8),
                FilledButton(key: const Key('folder-save'), onPressed: _addFolder, child: const Text('Add folder')),
                const SizedBox(height: 20),
                TextField(
                  key: const Key('file-query'),
                  controller: _query,
                  decoration: const InputDecoration(labelText: 'Search', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'name', label: Text('Name')),
                    ButtonSegment(value: 'type', label: Text('Type')),
                    ButtonSegment(value: 'recent', label: Text('Recent')),
                    ButtonSegment(value: 'content', label: Text('Content')),
                  ],
                  selected: {_kind},
                  onSelectionChanged: (value) => setState(() => _kind = value.first),
                ),
                const SizedBox(height: 8),
                OutlinedButton(key: const Key('file-search'), onPressed: _search, child: const Text('Search')),
                for (final hit in _hits) Text('${hit.name} · ${hit.folder}'),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
