import 'dart:async';

import 'package:flutter/material.dart';

import '../services/api_service.dart';

class FilesPage extends StatefulWidget {
  const FilesPage({super.key});

  @override
  State<FilesPage> createState() => _FilesPageState();
}

class _FilesPageState extends State<FilesPage> {
  final ApiService _apiService = ApiService();
  final TextEditingController _searchController = TextEditingController();

  List<Map<String, dynamic>> _files = [];
  List<String> _extensions = [];

  bool _isLoading = true;
  String? _error;

  String _search = '';
  String _selectedExtension = '';

  String _sortBy = 'modified_at';
  String _sortOrder = 'desc';

  int _currentPage = 1;
  int _totalPages = 1;
  int _totalCount = 0;
  static const int _pageSize = 50;

  Timer? _debounce;

  @override
  void initState() {
    super.initState();
    _loadExtensions();
    _loadFiles();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _searchController.dispose();
    super.dispose();
  }

  // ==========================================================
  // LOAD FILES
  // ==========================================================

  Future<void> _loadFiles({int page = 1}) async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final response = await _apiService.getFiles(
        search: _search,
        extension: _selectedExtension,
        sortBy: _sortBy,
        sortOrder: _sortOrder,
        page: page,
        pageSize: _pageSize,
      );

      if (!mounted) return;

      final files = response['files'];

      setState(() {
        _files = files is List
            ? files
                .whereType<Map>()
                .map((f) => Map<String, dynamic>.from(f))
                .toList()
            : [];

        _totalCount = (response['count'] as num?)?.toInt() ?? 0;
        _currentPage = (response['page'] as num?)?.toInt() ?? page;
        _totalPages = (response['total_pages'] as num?)?.toInt() ?? 1;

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
  // LOAD EXTENSIONS (for filter dropdown)
  // ==========================================================

  Future<void> _loadExtensions() async {
    try {
      final extensions = await _apiService.getFileExtensions();

      if (!mounted) return;

      setState(() {
        _extensions = extensions;
      });
    } catch (_) {
      // Non-fatal - filter dropdown just stays empty.
    }
  }

  // ==========================================================
  // SEARCH
  // ==========================================================

  void _onSearchChanged(String value) {
    _debounce?.cancel();

    _debounce = Timer(const Duration(milliseconds: 400), () {
      setState(() {
        _search = value.trim();
      });
      _loadFiles(page: 1);
    });
  }

  // ==========================================================
  // FILTER
  // ==========================================================

  void _onExtensionChanged(String? value) {
    setState(() {
      _selectedExtension = value ?? '';
    });
    _loadFiles(page: 1);
  }

  // ==========================================================
  // SORT
  // ==========================================================

  void _onSortTap(String field) {
    setState(() {
      if (_sortBy == field) {
        _sortOrder = _sortOrder == 'asc' ? 'desc' : 'asc';
      } else {
        _sortBy = field;
        // Sensible default direction per field.
        _sortOrder = field == 'name' || field == 'extension'
            ? 'asc'
            : 'desc';
      }
    });
    _loadFiles(page: 1);
  }

  // ==========================================================
  // FILE ICON
  // ==========================================================

  IconData _getFileIcon(String extension) {
    switch (extension.toLowerCase()) {
      case '.pdf':
        return Icons.picture_as_pdf_outlined;

      case '.doc':
      case '.docx':
        return Icons.description_outlined;

      case '.txt':
      case '.md':
        return Icons.article_outlined;

      case '.jpg':
      case '.jpeg':
      case '.png':
      case '.gif':
      case '.webp':
        return Icons.image_outlined;

      case '.mp4':
      case '.mov':
      case '.avi':
        return Icons.video_file_outlined;

      case '.mp3':
      case '.wav':
        return Icons.audio_file_outlined;

      case '.zip':
      case '.rar':
      case '.7z':
        return Icons.folder_zip_outlined;

      default:
        return Icons.insert_drive_file_outlined;
    }
  }

  // ==========================================================
  // FILE SIZE
  // ==========================================================

  String _formatFileSize(dynamic size) {
    final bytes = int.tryParse(
          size?.toString() ?? '',
        ) ??
        0;

    if (bytes < 1024) {
      return '$bytes B';
    }

    if (bytes < 1024 * 1024) {
      return '${(bytes / 1024).toStringAsFixed(1)} KB';
    }

    if (bytes < 1024 * 1024 * 1024) {
      return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
    }

    return '${(bytes / (1024 * 1024 * 1024)).toStringAsFixed(1)} GB';
  }

  // ==========================================================
  // DATE
  // ==========================================================

  String _formatDate(dynamic value) {
    if (value == null) {
      return 'Unknown';
    }

    final timestamp = double.tryParse(
      value.toString(),
    );

    if (timestamp == null) {
      return value.toString();
    }

    final date = DateTime.fromMillisecondsSinceEpoch(
      (timestamp * 1000).toInt(),
    );

    return '${date.year}-'
        '${date.month.toString().padLeft(2, '0')}-'
        '${date.day.toString().padLeft(2, '0')} '
        '${date.hour.toString().padLeft(2, '0')}:'
        '${date.minute.toString().padLeft(2, '0')}';
  }

  // ==========================================================
  // FILE ROW
  // ==========================================================

  Widget _buildFileRow(
    Map<String, dynamic> file,
  ) {
    final name = file['name']?.toString() ?? 'Unknown file';

    final extension =
        file['extension']?.toString() ?? '';

    final path =
        file['path']?.toString() ?? '';

    final size = file['size'];

    final modifiedAt =
        file['modified_at'];

    return Container(
      margin: const EdgeInsets.only(
        bottom: 8,
      ),
      padding: const EdgeInsets.symmetric(
        horizontal: 18,
        vertical: 14,
      ),
      decoration: BoxDecoration(
        color: Theme.of(context)
            .colorScheme
            .surfaceContainerHighest
            .withValues(alpha: 0.35),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          // --------------------------------------------------
          // ICON
          // --------------------------------------------------

          Container(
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
              _getFileIcon(extension),
              color: Theme.of(context)
                  .colorScheme
                  .primary,
            ),
          ),

          const SizedBox(width: 14),

          // --------------------------------------------------
          // NAME + PATH
          // --------------------------------------------------

          Expanded(
            flex: 4,
            child: Column(
              crossAxisAlignment:
                  CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 14,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  path,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 12,
                    color: Theme.of(context)
                        .colorScheme
                        .onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),

          const SizedBox(width: 20),

          // --------------------------------------------------
          // TYPE
          // --------------------------------------------------

          SizedBox(
            width: 70,
            child: Text(
              extension.isEmpty
                  ? 'File'
                  : extension.toUpperCase(),
              style: TextStyle(
                fontSize: 12,
                color: Theme.of(context)
                    .colorScheme
                    .onSurfaceVariant,
              ),
            ),
          ),

          // --------------------------------------------------
          // SIZE
          // --------------------------------------------------

          SizedBox(
            width: 90,
            child: Text(
              _formatFileSize(size),
              textAlign: TextAlign.right,
              style: const TextStyle(
                fontSize: 12,
              ),
            ),
          ),

          const SizedBox(width: 24),

          // --------------------------------------------------
          // MODIFIED
          // --------------------------------------------------

          SizedBox(
            width: 145,
            child: Text(
              _formatDate(modifiedAt),
              textAlign: TextAlign.right,
              style: TextStyle(
                fontSize: 12,
                color: Theme.of(context)
                    .colorScheme
                    .onSurfaceVariant,
              ),
            ),
          ),

          const SizedBox(width: 12),

          // --------------------------------------------------
          // ACTIONS
          // --------------------------------------------------

          SizedBox(
            width: 88,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                IconButton(
                  tooltip: 'Open',
                  visualDensity: VisualDensity.compact,
                  icon: const Icon(Icons.open_in_new_rounded, size: 18),
                  onPressed: () => _openFile(path),
                ),
                IconButton(
                  tooltip: 'Delete',
                  visualDensity: VisualDensity.compact,
                  icon: Icon(
                    Icons.delete_outline_rounded,
                    size: 18,
                    color: Theme.of(context).colorScheme.error,
                  ),
                  onPressed: () => _confirmDeleteFile(path, name),
                ),
              ],
            ),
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
        await _loadFiles(page: _currentPage);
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

  void _showMessage(String message, {bool isError = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor:
            isError ? Theme.of(context).colorScheme.error : null,
      ),
    );
  }

  // ==========================================================
  // HEADER
  // ==========================================================

  Widget _buildHeader() {
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment:
                CrossAxisAlignment.start,
            children: [
              const Text(
                'Files',
                style: TextStyle(
                  fontSize: 28,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                _isLoading
                    ? 'Loading...'
                    : '$_totalCount indexed file'
                        '${_totalCount == 1 ? '' : 's'}',
                style: TextStyle(
                  color: Theme.of(context)
                      .colorScheme
                      .onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),

        FilledButton.icon(
          onPressed: _isLoading
              ? null
              : () => _loadFiles(page: _currentPage),
          icon: const Icon(
            Icons.refresh,
            size: 18,
          ),
          label: const Text('Refresh'),
        ),
      ],
    );
  }

  // ==========================================================
  // TOOLBAR (search + filter)
  // ==========================================================

  Widget _buildToolbar() {
    return Row(
      children: [
        // ----------------------------------------------------
        // SEARCH
        // ----------------------------------------------------

        Expanded(
          child: TextField(
            controller: _searchController,
            onChanged: _onSearchChanged,
            decoration: InputDecoration(
              hintText: 'Search by name or path...',
              prefixIcon: const Icon(Icons.search, size: 20),
              suffixIcon: _search.isEmpty
                  ? null
                  : IconButton(
                      icon: const Icon(Icons.close, size: 18),
                      onPressed: () {
                        _searchController.clear();
                        _debounce?.cancel();
                        setState(() {
                          _search = '';
                        });
                        _loadFiles(page: 1);
                      },
                    ),
              isDense: true,
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 14,
                vertical: 12,
              ),
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(10),
                borderSide: BorderSide(
                  color: Theme.of(context)
                      .colorScheme
                      .outlineVariant,
                ),
              ),
            ),
          ),
        ),

        const SizedBox(width: 12),

        // ----------------------------------------------------
        // TYPE FILTER
        // ----------------------------------------------------

        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(10),
            border: Border.all(
              color: Theme.of(context)
                  .colorScheme
                  .outlineVariant,
            ),
          ),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<String>(
              value: _selectedExtension.isEmpty
                  ? ''
                  : _selectedExtension,
              onChanged: _onExtensionChanged,
              isDense: true,
              items: [
                const DropdownMenuItem(
                  value: '',
                  child: Text('All types'),
                ),
                ..._extensions.map(
                  (ext) => DropdownMenuItem(
                    value: ext,
                    child: Text(ext.toUpperCase()),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  // ==========================================================
  // SORTABLE COLUMN HEADER
  // ==========================================================

  Widget _buildSortableHeader(
    String label,
    String field, {
    TextAlign align = TextAlign.left,
  }) {
    final isActive = _sortBy == field;

    final arrow = !isActive
        ? null
        : Icon(
            _sortOrder == 'asc'
                ? Icons.arrow_upward_rounded
                : Icons.arrow_downward_rounded,
            size: 13,
            color: Theme.of(context).colorScheme.primary,
          );

    final children = <Widget>[
      Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w700,
          color: isActive
              ? Theme.of(context).colorScheme.primary
              : null,
        ),
      ),
      if (arrow != null) ...[
        const SizedBox(width: 4),
        arrow,
      ],
    ];

    return InkWell(
      onTap: () => _onSortTap(field),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: align == TextAlign.right
            ? MainAxisAlignment.end
            : MainAxisAlignment.start,
        children:
            align == TextAlign.right ? children.reversed.toList() : children,
      ),
    );
  }

  // ==========================================================
  // TABLE HEADER
  // ==========================================================

  Widget _buildTableHeader() {
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: 18,
        vertical: 12,
      ),
      child: Row(
        children: [
          const SizedBox(width: 58),

          Expanded(
            flex: 4,
            child: _buildSortableHeader('NAME', 'name'),
          ),

          const SizedBox(width: 20),

          SizedBox(
            width: 70,
            child: _buildSortableHeader('TYPE', 'extension'),
          ),

          SizedBox(
            width: 90,
            child: _buildSortableHeader(
              'SIZE',
              'size',
              align: TextAlign.right,
            ),
          ),

          const SizedBox(width: 24),

          SizedBox(
            width: 145,
            child: _buildSortableHeader(
              'MODIFIED',
              'modified_at',
              align: TextAlign.right,
            ),
          ),

          const SizedBox(width: 12),

          const SizedBox(
            width: 88,
            child: Text(
              'ACTIONS',
              textAlign: TextAlign.right,
              style: TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // PAGINATION CONTROLS
  // ==========================================================

  Widget _buildPaginationControls() {
    if (_totalPages <= 1) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: 18,
        vertical: 10,
      ),
      decoration: BoxDecoration(
        border: Border(
          top: BorderSide(
            color: Theme.of(context).colorScheme.outlineVariant,
          ),
        ),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            'Page $_currentPage of $_totalPages',
            style: TextStyle(
              fontSize: 12,
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
          Row(
            children: [
              IconButton(
                onPressed: (!_isLoading && _currentPage > 1)
                    ? () => _loadFiles(page: _currentPage - 1)
                    : null,
                icon: const Icon(Icons.chevron_left_rounded),
              ),
              IconButton(
                onPressed: (!_isLoading && _currentPage < _totalPages)
                    ? () => _loadFiles(page: _currentPage + 1)
                    : null,
                icon: const Icon(Icons.chevron_right_rounded),
              ),
            ],
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // EMPTY STATE
  // ==========================================================

  Widget _buildEmptyState() {
    final isFiltered = _search.isNotEmpty || _selectedExtension.isNotEmpty;

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(60),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              isFiltered
                  ? Icons.search_off_rounded
                  : Icons.folder_open_outlined,
              size: 64,
              color: Theme.of(context)
                  .colorScheme
                  .onSurfaceVariant,
            ),
            const SizedBox(height: 18),
            Text(
              isFiltered ? 'No matching files' : 'No indexed files',
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              isFiltered
                  ? 'Try a different search term or filter.'
                  : 'No files are currently indexed in the database.',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Theme.of(context)
                    .colorScheme
                    .onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // ERROR STATE
  // ==========================================================

  Widget _buildErrorState() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(40),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.error_outline,
              size: 52,
            ),
            const SizedBox(height: 16),
            const Text(
              'Unable to load files',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              _error ?? 'Unknown error',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Theme.of(context)
                    .colorScheme
                    .onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: () => _loadFiles(page: _currentPage),
              child: const Text('Try Again'),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // LOADING STATE
  // ==========================================================

  Widget _buildLoadingState() {
    return const Center(
      child: CircularProgressIndicator(),
    );
  }

  // ==========================================================
  // BUILD
  // ==========================================================

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            crossAxisAlignment:
                CrossAxisAlignment.start,
            children: [
              _buildHeader(),

              const SizedBox(height: 20),

              _buildToolbar(),

              const SizedBox(height: 20),

              Expanded(
                child: Container(
                  width: double.infinity,
                  decoration: BoxDecoration(
                    color: Theme.of(context)
                        .colorScheme
                        .surface,
                    borderRadius:
                        BorderRadius.circular(16),
                    border: Border.all(
                      color: Theme.of(context)
                          .colorScheme
                          .outlineVariant,
                    ),
                  ),
                  child: _isLoading && _files.isEmpty
                      ? _buildLoadingState()
                      : _error != null
                          ? _buildErrorState()
                          : _files.isEmpty
                              ? _buildEmptyState()
                              : Column(
                                  children: [
                                    _buildTableHeader(),

                                    Divider(
                                      height: 1,
                                      color: Theme.of(
                                              context)
                                          .colorScheme
                                          .outlineVariant,
                                    ),

                                    Expanded(
                                      child:
                                          ListView.builder(
                                        padding:
                                            const EdgeInsets
                                                .all(12),
                                        itemCount:
                                            _files.length,
                                        itemBuilder:
                                            (
                                          context,
                                          index,
                                        ) {
                                          return _buildFileRow(
                                            _files[index],
                                          );
                                        },
                                      ),
                                    ),

                                    _buildPaginationControls(),
                                  ],
                                ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}