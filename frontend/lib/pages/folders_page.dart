// cSpell: disable
import 'package:flutter/material.dart';

import '../services/api_service.dart';

class FoldersPage extends StatefulWidget {
  const FoldersPage({super.key});

  @override
  State<FoldersPage> createState() => _FoldersPageState();
}

class _FoldersPageState extends State<FoldersPage> {
  final ApiService _apiService = ApiService();
  final TextEditingController _searchController = TextEditingController();

  bool _isLoading = true;
  String? _error;

  // ----------------------------------------------------------
  // "All folders" (flat, searchable) list state
  // ----------------------------------------------------------

  List<Map<String, dynamic>> _folders = [];
  String _search = '';

  // ----------------------------------------------------------
  // "Browse" (breadcrumb) state - null path = top-level list
  // ----------------------------------------------------------

  final List<String> _pathStack = [];
  List<Map<String, dynamic>> _subfolders = [];
  List<Map<String, dynamic>> _folderFiles = [];

  String? get _currentPath =>
      _pathStack.isEmpty ? null : _pathStack.last;

  @override
  void initState() {
    super.initState();
    _loadFolders();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  // ==========================================================
  // LOAD - top level list
  // ==========================================================

  Future<void> _loadFolders() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final folders = await _apiService.getFolders(search: _search);

      if (!mounted) return;

      setState(() {
        _folders = folders;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        _error = e.toString();
        _isLoading = false;
      });
    }
  }

  // ==========================================================
  // LOAD - contents of current path
  // ==========================================================

  Future<void> _loadContents() async {
    final path = _currentPath;
    if (path == null) return;

    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final data = await _apiService.getFolderContents(path);

      if (!mounted) return;

      final subfolders = data['subfolders'];
      final files = data['files'];

      setState(() {
        _subfolders = subfolders is List
            ? subfolders
                .whereType<Map>()
                .map((f) => Map<String, dynamic>.from(f))
                .toList()
            : [];

        _folderFiles = files is List
            ? files
                .whereType<Map>()
                .map((f) => Map<String, dynamic>.from(f))
                .toList()
            : [];

        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        _error = e.toString();
        _isLoading = false;
      });
    }
  }

  Future<void> _refresh() {
    return _currentPath == null ? _loadFolders() : _loadContents();
  }

  // ==========================================================
  // NAVIGATION
  // ==========================================================

  void _openFolder(String path) {
    setState(() {
      _pathStack.add(path);
    });
    _loadContents();
  }

  void _goToBreadcrumb(int index) {
    // index == -1 means "back to All Folders"
    setState(() {
      if (index < 0) {
        _pathStack.clear();
      } else {
        _pathStack.removeRange(index + 1, _pathStack.length);
      }
    });

    _currentPath == null ? _loadFolders() : _loadContents();
  }

  // ==========================================================
  // SEARCH (top-level list only)
  // ==========================================================

  void _onSearchChanged(String value) {
    setState(() {
      _search = value.trim();
    });
    _loadFolders();
  }

  // ==========================================================
  // SNACKBAR HELPERS
  // ==========================================================

  void _showMessage(String message, {bool isError = false}) {
    if (!mounted) return;

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: isError
            ? Theme.of(context).colorScheme.error
            : null,
      ),
    );
  }

  // ==========================================================
  // CREATE FOLDER
  // ==========================================================

  Future<void> _showCreateFolderDialog() async {
    final parentController = TextEditingController(
      text: _currentPath ?? '',
    );
    final nameController = TextEditingController();

    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('New folder'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: parentController,
              decoration: const InputDecoration(
                labelText: 'Parent folder path',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: nameController,
              autofocus: true,
              decoration: const InputDecoration(
                labelText: 'Folder name',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Create'),
          ),
        ],
      ),
    );

    if (result != true) return;

    final parentPath = parentController.text.trim();
    final folderName = nameController.text.trim();

    if (parentPath.isEmpty || folderName.isEmpty) {
      _showMessage('Parent path and folder name are required.',
          isError: true);
      return;
    }

    try {
      final response = await _apiService.createFolder(
        parentPath,
        folderName,
      );

      if (response['success'] == true) {
        _showMessage('Folder created.');
        await _refresh();
      } else {
        _showMessage(
          response['error']?.toString() ?? 'Could not create folder.',
          isError: true,
        );
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // RENAME FOLDER
  // ==========================================================

  Future<void> _showRenameDialog(Map<String, dynamic> folder) async {
    final nameController = TextEditingController(
      text: folder['name']?.toString() ?? '',
    );

    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Rename folder'),
        content: TextField(
          controller: nameController,
          autofocus: true,
          decoration: const InputDecoration(labelText: 'New name'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Rename'),
          ),
        ],
      ),
    );

    if (result != true) return;

    final newName = nameController.text.trim();
    final path = folder['path']?.toString() ?? '';

    if (newName.isEmpty || path.isEmpty) return;

    try {
      final response = await _apiService.renameFolder(path, newName);

      if (response['success'] == true) {
        _showMessage('Folder renamed. Syncing...');
        final newPath = response['new_path']?.toString();
        if (newPath != null) {
          await _apiService.syncFolder(newPath);
        }
        await _refresh();
      } else {
        _showMessage(
          response['error']?.toString() ?? 'Could not rename folder.',
          isError: true,
        );
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // MOVE FOLDER
  // ==========================================================

  Future<void> _showMoveDialog(Map<String, dynamic> folder) async {
    final destinationController = TextEditingController();

    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Move folder'),
        content: TextField(
          controller: destinationController,
          autofocus: true,
          decoration: const InputDecoration(
            labelText: 'Destination parent folder path',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Move'),
          ),
        ],
      ),
    );

    if (result != true) return;

    final destination = destinationController.text.trim();
    final path = folder['path']?.toString() ?? '';

    if (destination.isEmpty || path.isEmpty) return;

    try {
      final response = await _apiService.moveFolder(path, destination);

      if (response['success'] == true) {
        _showMessage('Folder moved. Syncing...');
        final newPath = response['new_path']?.toString();
        if (newPath != null) {
          await _apiService.syncFolder(newPath);
        }
        await _refresh();
      } else {
        _showMessage(
          response['error']?.toString() ?? 'Could not move folder.',
          isError: true,
        );
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // DELETE FOLDER
  // ==========================================================

  Future<void> _confirmDelete(Map<String, dynamic> folder) async {
    final path = folder['path']?.toString() ?? '';
    final name = folder['name']?.toString() ?? path;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete folder'),
        content: Text(
          'Delete "$name"? This cannot be undone. '
          'The folder must be empty.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(context).colorScheme.error,
            ),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );

    if (confirmed != true || path.isEmpty) return;

    try {
      final response = await _apiService.deleteFolder(path);

      if (response['success'] == true) {
        _showMessage('Folder deleted.');
        await _refresh();
      } else {
        _showMessage(
          response['error']?.toString() ?? 'Could not delete folder.',
          isError: true,
        );
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // OPEN IN FINDER/EXPLORER
  // ==========================================================

  Future<void> _openInSystemExplorer(String path) async {
    try {
      final response = await _apiService.openFolder(path);
      if (response['success'] != true) {
        _showMessage('Could not open folder.', isError: true);
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // INDEX + SYNC
  // ==========================================================

  Future<void> _indexAndSync(String path) async {
    _showMessage('Indexing $path ...');

    try {
      // Both calls return {"success": false, "error": ...} on
      // failure instead of throwing, so the old version reported
      // "Indexed and synced." even when nothing had happened.
      final index = await _apiService.indexFolder(path);

      if (index['success'] == false) {
        _showMessage(
          (index['error'] ?? 'Indexing failed.').toString(),
          isError: true,
        );
        return;
      }

      final sync = await _apiService.syncFolder(path);

      if (sync['success'] == false) {
        _showMessage(
          (sync['error'] ?? 'Sync failed.').toString(),
          isError: true,
        );
        return;
      }

      final int newFiles =
          int.tryParse(sync['new_inserted']?.toString() ?? '0') ?? 0;
      final int updated =
          int.tryParse(sync['modified_updated']?.toString() ?? '0') ?? 0;
      final int embedded =
          (int.tryParse(sync['rag_new_indexed']?.toString() ?? '0') ?? 0) +
              (int.tryParse(sync['rag_modified_updated']?.toString() ?? '0') ??
                  0);

      final int changed = newFiles + updated;

      _showMessage(
        changed == 0
            ? 'Already up to date.'
            : 'Synced $changed file(s); '
                '$embedded searchable in RAG.',
      );

      await _refresh();
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // FORMATTERS
  // ==========================================================

  String _formatSize(dynamic bytes) {
    final value = bytes is num
        ? bytes.toDouble()
        : double.tryParse(bytes?.toString() ?? '') ?? 0;

    if (value < 1024) return '${value.toInt()} B';
    if (value < 1024 * 1024) return '${(value / 1024).toStringAsFixed(1)} KB';
    if (value < 1024 * 1024 * 1024) {
      return '${(value / (1024 * 1024)).toStringAsFixed(1)} MB';
    }
    return '${(value / (1024 * 1024 * 1024)).toStringAsFixed(1)} GB';
  }

  // ==========================================================
  // HEADER
  // ==========================================================

  Widget _buildHeader() {
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Folders',
                style: TextStyle(
                  fontSize: 28,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 6),
              _buildBreadcrumbs(),
            ],
          ),
        ),
        IconButton(
          tooltip: 'Refresh',
          onPressed: _isLoading ? null : _refresh,
          icon: const Icon(Icons.refresh_rounded),
        ),
        const SizedBox(width: 8),
        FilledButton.icon(
          onPressed: _showCreateFolderDialog,
          icon: const Icon(Icons.create_new_folder_outlined, size: 18),
          label: const Text('New Folder'),
        ),
      ],
    );
  }

  Widget _buildBreadcrumbs() {
    final crumbs = <Widget>[
      InkWell(
        onTap: () => _goToBreadcrumb(-1),
        child: Text(
          'All Folders',
          style: TextStyle(
            color: _pathStack.isEmpty
                ? Theme.of(context).colorScheme.onSurfaceVariant
                : Theme.of(context).colorScheme.primary,
            fontWeight: FontWeight.w600,
            fontSize: 13,
          ),
        ),
      ),
    ];

    for (var i = 0; i < _pathStack.length; i++) {
      final segment = _pathStack[i].split(RegExp(r'[\\/]')).last;
      crumbs.add(
        Text(
          '  /  ',
          style: TextStyle(
            color: Theme.of(context).colorScheme.onSurfaceVariant,
          ),
        ),
      );
      crumbs.add(
        InkWell(
          onTap: () => _goToBreadcrumb(i),
          child: Text(
            segment.isEmpty ? _pathStack[i] : segment,
            style: TextStyle(
              color: i == _pathStack.length - 1
                  ? Theme.of(context).colorScheme.onSurfaceVariant
                  : Theme.of(context).colorScheme.primary,
              fontWeight: FontWeight.w600,
              fontSize: 13,
            ),
          ),
        ),
      );
    }

    return Wrap(children: crumbs);
  }

  // ==========================================================
  // FOLDER CARD (top-level list mode)
  // ==========================================================

  Widget _buildFolderCard(Map<String, dynamic> folder) {
    final path = folder['path']?.toString() ?? '';
    final name = folder['name']?.toString() ?? path;
    final fileCount = (folder['file_count'] as num?)?.toInt() ?? 0;
    final totalSize = folder['total_size'];

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      color: Theme.of(context)
          .colorScheme
          .surfaceContainerHighest
          .withValues(alpha: 0.35),
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
      ),
      clipBehavior: Clip.antiAlias,
      child: ListTile(
        onTap: () => _openFolder(path),
        leading: Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(10),
            color: Theme.of(context)
                .colorScheme
                .primary
                .withValues(alpha: 0.10),
          ),
          child: Icon(
            Icons.folder_rounded,
            color: Theme.of(context).colorScheme.primary,
          ),
        ),
        title: Text(
          name,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
        ),
        subtitle: Text(
          path,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            fontSize: 12,
            color: Theme.of(context).colorScheme.onSurfaceVariant,
          ),
        ),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              '$fileCount file${fileCount == 1 ? '' : 's'} · '
              '${_formatSize(totalSize)}',
              style: TextStyle(
                fontSize: 12,
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
            IconButton(
              tooltip: 'Open in file explorer',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.open_in_new_rounded, size: 18),
              onPressed: () => _openInSystemExplorer(path),
            ),
            _buildFolderMenu(folder),
          ],
        ),
      ),
    );
  }

  Widget _buildFolderMenu(Map<String, dynamic> folder) {
    final path = folder['path']?.toString() ?? '';

    return PopupMenuButton<String>(
      onSelected: (value) {
        switch (value) {
          case 'open':
            _openFolder(path);
            break;
          case 'explorer':
            _openInSystemExplorer(path);
            break;
          case 'rename':
            _showRenameDialog(folder);
            break;
          case 'move':
            _showMoveDialog(folder);
            break;
          case 'index':
            _indexAndSync(path);
            break;
          case 'delete':
            _confirmDelete(folder);
            break;
        }
      },
      itemBuilder: (context) => const [
        PopupMenuItem(value: 'open', child: Text('Open')),
        PopupMenuItem(
          value: 'explorer',
          child: Text('Show in file explorer'),
        ),
        PopupMenuItem(value: 'rename', child: Text('Rename')),
        PopupMenuItem(value: 'move', child: Text('Move')),
        PopupMenuItem(value: 'index', child: Text('Index / Sync')),
        PopupMenuItem(value: 'delete', child: Text('Delete')),
      ],
    );
  }

  // ==========================================================
  // BROWSE VIEW (contents of current path)
  // ==========================================================

  Widget _buildBrowseList() {
    if (_subfolders.isEmpty && _folderFiles.isEmpty) {
      return _buildEmptyState(
        icon: Icons.folder_off_outlined,
        title: 'This folder is empty',
        message: 'No indexed subfolders or files here.',
      );
    }

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        ..._subfolders.map((folder) => _buildFolderCard(folder)),
        if (_subfolders.isNotEmpty && _folderFiles.isNotEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(
              'FILES',
              style: TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w700,
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ),
        ..._folderFiles.map((file) => _buildFileRow(file)),
      ],
    );
  }

  Widget _buildFileRow(Map<String, dynamic> file) {
    final name = file['name']?.toString() ?? 'Unknown file';
    final path = file['path']?.toString() ?? '';
    final size = file['size'];

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
      decoration: BoxDecoration(
        color: Theme.of(context)
            .colorScheme
            .surfaceContainerHighest
            .withValues(alpha: 0.2),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          Icon(
            Icons.insert_drive_file_outlined,
            size: 20,
            color: Theme.of(context).colorScheme.onSurfaceVariant,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              name,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 13),
            ),
          ),
          Text(
            _formatSize(size),
            style: TextStyle(
              fontSize: 12,
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
          IconButton(
            tooltip: 'Open',
            visualDensity: VisualDensity.compact,
            icon: const Icon(Icons.open_in_new_rounded, size: 18),
            onPressed: path.isEmpty ? null : () => _openFile(path),
          ),
          IconButton(
            tooltip: 'Delete',
            visualDensity: VisualDensity.compact,
            icon: Icon(
              Icons.delete_outline_rounded,
              size: 18,
              color: Theme.of(context).colorScheme.error,
            ),
            onPressed:
                path.isEmpty ? null : () => _confirmDeleteFile(path, name),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // FILE ACTIONS (open / delete)
  // ==========================================================

  Future<void> _openFile(String path) async {
    try {
      final response = await _apiService.openFile(path);
      if (response['success'] != true) {
        _showMessage(
          response['error']?.toString() ?? 'Could not open file.',
          isError: true,
        );
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  Future<void> _confirmDeleteFile(String path, String name) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete file'),
        content: Text('Delete "$name" permanently?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(context).colorScheme.error,
            ),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      final response = await _apiService.deleteFile(path);

      if (response['success'] == true) {
        _showMessage('File deleted.');
        await _refresh();
      } else {
        _showMessage(
          response['error']?.toString() ?? 'Could not delete file.',
          isError: true,
        );
      }
    } catch (e) {
      _showMessage(e.toString(), isError: true);
    }
  }

  // ==========================================================
  // TOOLBAR (search, top-level only)
  // ==========================================================

  Widget _buildToolbar() {
    return TextField(
      controller: _searchController,
      onChanged: _onSearchChanged,
      decoration: InputDecoration(
        hintText: 'Search folders by name or path...',
        prefixIcon: const Icon(Icons.search, size: 20),
        isDense: true,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 14,
          vertical: 12,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(
            color: Theme.of(context).colorScheme.outlineVariant,
          ),
        ),
      ),
    );
  }

  // ==========================================================
  // STATES
  // ==========================================================

  Widget _buildEmptyState({
    required IconData icon,
    required String title,
    required String message,
  }) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(60),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              size: 64,
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
            const SizedBox(height: 18),
            Text(
              title,
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildErrorState() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(40),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.error_outline, size: 52),
            const SizedBox(height: 16),
            const Text(
              'Unable to load folders',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            Text(
              _error ?? 'Unknown error',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _refresh,
              child: const Text('Try Again'),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // BUILD
  // ==========================================================

  @override
  Widget build(BuildContext context) {
    final isBrowsing = _currentPath != null;

    Widget body;

    if (_isLoading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (_error != null) {
      body = _buildErrorState();
    } else if (isBrowsing) {
      body = _buildBrowseList();
    } else if (_folders.isEmpty) {
      body = _buildEmptyState(
        icon: Icons.folder_open_outlined,
        title: _search.isEmpty ? 'No indexed folders' : 'No matching folders',
        message: _search.isEmpty
            ? 'Index a directory to see folders here.'
            : 'Try a different search term.',
 
      );
    } else {
      body = ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: _folders.length,
        itemBuilder: (context, index) => _buildFolderCard(_folders[index]),
      );
    }

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildHeader(),
              const SizedBox(height: 20),
              if (!isBrowsing) ...[
                _buildToolbar(),
                const SizedBox(height: 20),
              ],
              Expanded(
                child: Container(
                  width: double.infinity,
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surface,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: Theme.of(context).colorScheme.outlineVariant,
                    ),
                  ),
                  child: body,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}