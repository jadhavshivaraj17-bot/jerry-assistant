import 'catalog.dart';

/// Commands that read or change the folders the person chose.
const fileCatalogCommands = {
  'search_files',
  'open_file',
  'reveal_file',
  'copy_file',
  'create_folder',
  'move_file',
  'rename_file',
};

class FileAct {
  const FileAct({required this.ok, required this.message, this.path, this.bytesName});

  final bool ok;
  final String message;
  final String? path;
  final String? bytesName;
}

FileAct applyFileCommand(FileCatalog catalog, String name, Map<String, String> args) {
  switch (name) {
    case 'search_files':
      final hits = catalog.search(args['kind'] ?? 'name', args['query'] ?? '');
      return FileAct(ok: true, message: describeFiles(hits));
    case 'open_file':
    case 'reveal_file':
      final file = _named(catalog, args['name'] ?? '');
      if (file == null) {
        return const FileAct(ok: true, message: 'That file is not in a folder you chose.');
      }
      final verb = name == 'open_file' ? 'Open' : 'Reveal';
      return FileAct(ok: true, message: '$verb ${file.name} in ${file.folder}.', path: _path(file));
    case 'copy_file':
      final file = _named(catalog, args['name'] ?? '');
      if (file == null) {
        return const FileAct(ok: true, message: 'That file is not in a folder you chose.');
      }
      if (!file.canSend) {
        return FileAct(ok: false, message: 'That file is over the relay limit of $relayFileLimit bytes.');
      }
      return FileAct(ok: true, message: 'Copy ${file.name} to the other laptop.', path: _path(file), bytesName: file.name);
    case 'create_folder':
      final label = (args['name'] ?? '').trim();
      if (catalog.folders.containsKey(label)) {
        return FileAct(ok: true, message: 'Create the folder $label on the laptop.');
      }
      final error = catalog.grant(label, contentSearch: false, consented: true, consentRequired: false);
      if (error != null) {
        return FileAct(ok: false, message: error);
      }
      return FileAct(ok: true, message: 'Create the folder $label on the laptop.');
    case 'move_file':
      final file = _named(catalog, args['name'] ?? '');
      final folder = (args['folder'] ?? '').trim();
      if (file == null) {
        return const FileAct(ok: true, message: 'That file is not in a folder you chose.');
      }
      if (!catalog.folders.containsKey(folder)) {
        final error = catalog.grant(folder, contentSearch: false, consented: true, consentRequired: false);
        if (error != null) {
          return FileAct(ok: false, message: error);
        }
      }
      _replace(
        catalog,
        file,
        StoredFile(name: file.name, kind: file.kind, folder: folder, modified: file.modified, size: file.size, path: file.path, text: file.text),
      );
      return FileAct(ok: true, message: 'Move ${file.name} to $folder.', path: _path(file));
    case 'rename_file':
      final file = _named(catalog, args['name'] ?? '');
      final to = (args['to'] ?? '').trim();
      if (file == null) {
        return const FileAct(ok: true, message: 'That file is not in a folder you chose.');
      }
      if (!RegExp(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$').hasMatch(to)) {
        return const FileAct(ok: false, message: 'Name the new file.');
      }
      _replace(
        catalog,
        file,
        StoredFile(name: to, kind: file.kind, folder: file.folder, modified: file.modified, size: file.size, path: file.path, text: file.text),
      );
      return FileAct(ok: true, message: 'Rename the file to $to.', path: _path(file));
    default:
      return const FileAct(ok: false, message: 'That laptop command is not one I can run.');
  }
}

StoredFile? _named(FileCatalog catalog, String name) {
  final needle = name.trim().toLowerCase();
  if (needle.isEmpty) {
    return null;
  }
  for (final file in catalog.files) {
    if (file.name.toLowerCase() == needle) {
      return file;
    }
  }
  return null;
}

String? _path(StoredFile file) => file.path.trim().isEmpty ? null : file.path;

void _replace(FileCatalog catalog, StoredFile previous, StoredFile next) {
  final index = catalog.files.indexOf(previous);
  if (index >= 0) {
    catalog.files[index] = next;
  }
}
