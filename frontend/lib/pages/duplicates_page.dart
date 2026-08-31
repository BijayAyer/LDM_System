import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/api_service.dart';

class DuplicatesPage extends StatefulWidget {
  const DuplicatesPage({super.key});

  @override
  State<DuplicatesPage> createState() => _DuplicatesPageState();
}

class _DuplicatesPageState extends State<DuplicatesPage> {
  // ============================================================
  // COLORS (matches app.dart)
  // ============================================================

  static const Color primaryPurple = Color(0xFF6C5DD3);
  static const Color background = Color(0xFFF6F6FB);
  static const Color darkNavy = Color(0xFF1E1B2E);
  static const Color secondaryText = Color(0xFF8A8A9A);
  static const Color successGreen = Color(0xFF45B97C);
  static const Color errorRed = Color(0xFFD9536B);

  final ApiService _apiService = ApiService();

  bool loading = true;
  String? error;

  List<Map<String, dynamic>> duplicateGroups = [];
  int totalGroupsFound = 0;
  int returnedGroups = 0;

  int currentPage = 1;
  int totalPages = 1;
  static const int pageSize = 20;

  final Set<int> expandedGroups = {};

  @override
  void initState() {
    super.initState();
    loadDuplicates();
  }

  // ============================================================
  // LOAD DATA
  // ============================================================

  Future<void> loadDuplicates({int page = 1}) async {
    setState(() {
      loading = true;
      error = null;
    });

    try {
      final response = await _apiService.getDuplicates(
        page: page,
        pageSize: pageSize,
      );

      if (!mounted) return;

      final groups = response['duplicate_groups'];

      setState(() {
        duplicateGroups = groups is List
            ? groups.whereType<Map>().map(
                (g) => Map<String, dynamic>.from(g),
              ).toList()
            : [];

        totalGroupsFound =
            (response['total_duplicate_groups_found'] as num?)
                    ?.toInt() ??
                0;

        returnedGroups =
            (response['returned_duplicate_groups'] as num?)
                    ?.toInt() ??
                0;

        currentPage =
            (response['page'] as num?)?.toInt() ?? page;

        totalPages =
            (response['total_pages'] as num?)?.toInt() ?? 1;

        // Collapse any expanded cards from the previous page
        // so state doesn't leak across pages.
        expandedGroups.clear();

        loading = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        loading = false;
        error = e.toString();
      });
    }
  }

  // ============================================================
  // HELPERS
  // ============================================================

  String _formatSize(dynamic bytes) {
    final num? value = bytes is num
        ? bytes
        : num.tryParse(bytes?.toString() ?? '');

    if (value == null) return 'Unknown size';

    final double size = value.toDouble();

    if (size >= 1024 * 1024 * 1024) {
      return '${(size / (1024 * 1024 * 1024)).toStringAsFixed(2)} GB';
    }
    if (size >= 1024 * 1024) {
      return '${(size / (1024 * 1024)).toStringAsFixed(2)} MB';
    }
    if (size >= 1024) {
      return '${(size / 1024).toStringAsFixed(1)} KB';
    }
    return '$size B';
  }

  String _formatDate(dynamic epochSeconds) {
    final double? seconds = epochSeconds is num
        ? epochSeconds.toDouble()
        : double.tryParse(epochSeconds?.toString() ?? '');

    if (seconds == null) return 'Unknown date';

    final date = DateTime.fromMillisecondsSinceEpoch(
      (seconds * 1000).round(),
    );

    const months = [
      'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
      'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
    ];

    return '${months[date.month - 1]} ${date.day}, ${date.year}';
  }

  int _wastedBytesForGroup(Map<String, dynamic> group) {
    final files = group['files'];
    if (files is! List || files.isEmpty) return 0;

    final first = files.first;
    final size = first is Map
        ? (first['size'] as num?)?.toInt() ?? 0
        : 0;

    final count = (group['duplicate_count'] as num?)?.toInt() ??
        files.length;

    final extraCopies = count - 1;

    // Every copy after the first is "wasted" space.
    return size * (extraCopies > 0 ? extraCopies : 0);
  }

  int get _totalWastedBytes {
    int total = 0;
    for (final group in duplicateGroups) {
      total += _wastedBytesForGroup(group);
    }
    return total;
  }

  // ============================================================
  // BUILD
  // ============================================================

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      body: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _buildHeader(),
            const SizedBox(height: 28),
            Expanded(child: _buildBody()),
          ],
        ),
      ),
    );
  }

  // ============================================================
  // HEADER
  // ============================================================

  Widget _buildHeader() {
    return Row(
      children: [
        Container(
          width: 52,
          height: 52,
          decoration: BoxDecoration(
            color: primaryPurple.withValues(alpha: 0.10),
            borderRadius: BorderRadius.circular(15),
          ),
          child: const Icon(
            Icons.copy_rounded,
            color: primaryPurple,
            size: 26,
          ),
        ),
        const SizedBox(width: 16),
        const Expanded(
          child: Text(
            'Duplicates',
            style: TextStyle(
              color: darkNavy,
              fontSize: 30,
              fontWeight: FontWeight.w800,
            ),
          ),
        ),
        IconButton(
          onPressed: loading
              ? null
              : () => loadDuplicates(page: currentPage),
          icon: const Icon(
            Icons.refresh_rounded,
            color: darkNavy,
          ),
        ),
      ],
    );
  }

  // ============================================================
  // BODY
  // ============================================================

  Widget _buildBody() {
    if (loading) {
      return const Center(
        child: CircularProgressIndicator(color: primaryPurple),
      );
    }

    if (error != null) {
      return _buildErrorState();
    }

    if (duplicateGroups.isEmpty) {
      return _buildEmptyState();
    }

    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildSummaryStats(),
          const SizedBox(height: 22),
          ...List.generate(
            duplicateGroups.length,
            (index) => Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: _buildGroupCard(duplicateGroups[index], index),
            ),
          ),
          _buildPaginationControls(),
        ],
      ),
    );
  }

  // ============================================================
  // PAGINATION CONTROLS
  // ============================================================

  Widget _buildPaginationControls() {
    if (totalPages <= 1) return const SizedBox.shrink();

    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 24),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          IconButton(
            onPressed: (!loading && currentPage > 1)
                ? () => loadDuplicates(page: currentPage - 1)
                : null,
            icon: const Icon(Icons.chevron_left_rounded),
            color: primaryPurple,
          ),
          Container(
            padding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 8,
            ),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(
                color: primaryPurple.withValues(alpha: 0.15),
              ),
            ),
            child: Text(
              'Page $currentPage of $totalPages',
              style: const TextStyle(
                color: darkNavy,
                fontWeight: FontWeight.w700,
                fontSize: 14,
              ),
            ),
          ),
          IconButton(
            onPressed: (!loading && currentPage < totalPages)
                ? () => loadDuplicates(page: currentPage + 1)
                : null,
            icon: const Icon(Icons.chevron_right_rounded),
            color: primaryPurple,
          ),
        ],
      ),
    );
  }

  // ============================================================
  // ERROR STATE
  // ============================================================

  Widget _buildErrorState() {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(
            Icons.error_outline_rounded,
            size: 56,
            color: errorRed,
          ),
          const SizedBox(height: 16),
          const Text(
            'Could not load duplicates',
            style: TextStyle(
              color: darkNavy,
              fontSize: 18,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 8),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 40),
            child: SelectableText(
              error ?? 'Unknown error',
              textAlign: TextAlign.center,
              style: const TextStyle(color: secondaryText),
            ),
          ),
          const SizedBox(height: 20),
          FilledButton(
            onPressed: loadDuplicates,
            style: FilledButton.styleFrom(
              backgroundColor: primaryPurple,
            ),
            child: const Text('Try Again'),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // EMPTY STATE
  // ============================================================

  Widget _buildEmptyState() {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(
            Icons.check_circle_outline_rounded,
            size: 56,
            color: successGreen,
          ),
          const SizedBox(height: 16),
          const Text(
            'No duplicates found',
            style: TextStyle(
              color: darkNavy,
              fontSize: 18,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 8),
          const Text(
            'Your indexed files are all unique.',
            style: TextStyle(color: secondaryText),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // SUMMARY STATS
  // ============================================================

  Widget _buildSummaryStats() {
    return Row(
      children: [
        Expanded(
          child: _statCard(
            'Duplicate Groups',
            '$totalGroupsFound',
            Icons.folder_copy_rounded,
          ),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: _statCard(
            'Showing',
            '$returnedGroups of $totalGroupsFound',
            Icons.visibility_rounded,
          ),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: _statCard(
            'Wasted Space',
            _formatSize(_totalWastedBytes),
            Icons.delete_sweep_rounded,
          ),
        ),
      ],
    );
  }

  Widget _statCard(String label, String value, IconData icon) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.045),
            blurRadius: 24,
            offset: const Offset(0, 6),
          ),
        ],
      ),
      child: Row(
        children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: primaryPurple.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Icon(icon, color: primaryPurple, size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  value,
                  style: const TextStyle(
                    color: darkNavy,
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
                Text(
                  label,
                  style: const TextStyle(
                    color: secondaryText,
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // GROUP CARD
  // ============================================================

  Widget _buildGroupCard(Map<String, dynamic> group, int index) {
    final files = group['files'];
    final fileList = files is List
        ? files.whereType<Map>().map(
            (f) => Map<String, dynamic>.from(f),
          ).toList()
        : <Map<String, dynamic>>[];

    final groupNumber = group['group_number'] ?? (index + 1);
    final duplicateCount =
        group['duplicate_count'] ?? fileList.length;

    final displayName = fileList.isNotEmpty
        ? (fileList.first['name']?.toString() ?? 'Untitled')
        : 'Group $groupNumber';

    final size = fileList.isNotEmpty ? fileList.first['size'] : null;

    final wasted = _wastedBytesForGroup(group);
    final expanded = expandedGroups.contains(index);

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.04),
            blurRadius: 20,
            offset: const Offset(0, 6),
          ),
        ],
      ),
      child: Column(
        children: [
          InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: () {
              setState(() {
                if (expanded) {
                  expandedGroups.remove(index);
                } else {
                  expandedGroups.add(index);
                }
              });
            },
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Row(
                children: [
                  Container(
                    width: 42,
                    height: 42,
                    decoration: BoxDecoration(
                      color: primaryPurple.withValues(alpha: 0.10),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: const Icon(
                      Icons.insert_drive_file_rounded,
                      color: primaryPurple,
                      size: 20,
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          displayName,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: darkNavy,
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Text(
                          '$duplicateCount copies • '
                          '${_formatSize(size)} each • '
                          '${_formatSize(wasted)} wasted',
                          style: const TextStyle(
                            color: secondaryText,
                            fontSize: 12,
                          ),
                        ),
                      ],
                    ),
                  ),
                  Icon(
                    expanded
                        ? Icons.keyboard_arrow_up_rounded
                        : Icons.keyboard_arrow_down_rounded,
                    color: secondaryText,
                  ),
                ],
              ),
            ),
          ),
          if (expanded)
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 0, 18, 18),
              child: Column(
                children: fileList
                    .map((file) => _buildFileRow(file))
                    .toList(),
              ),
            ),
        ],
      ),
    );
  }

  // ============================================================
  // FILE ACTIONS (open / delete)
  // ============================================================

  void _showMessage(String message, {bool isError = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: isError ? errorRed : null,
      ),
    );
  }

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

  Future<void> _confirmDeleteFile(String path) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete file'),
        content: Text(
          'Delete this file permanently?\n\n$path',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: errorRed),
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
        await loadDuplicates(page: currentPage);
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

  // ============================================================
  // FILE ROW (inside expanded group)
  // ============================================================

  Widget _buildFileRow(Map<String, dynamic> file) {
    final path = file['path']?.toString() ?? 'Unknown path';
    final size = file['size'];
    final modified = file['modified_at'];

    return Container(
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Padding(
            padding: EdgeInsets.only(top: 2),
            child: Icon(
              Icons.description_rounded,
              size: 16,
              color: secondaryText,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SelectableText(
                  path,
                  style: const TextStyle(
                    color: darkNavy,
                    fontSize: 12.5,
                    fontFamily: 'monospace',
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  '${_formatSize(size)} • Modified ${_formatDate(modified)}',
                  style: const TextStyle(
                    color: secondaryText,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: 'Open file',
            iconSize: 18,
            color: secondaryText,
            icon: const Icon(Icons.open_in_new_rounded),
            onPressed: () => _openFile(path),
          ),
          IconButton(
            tooltip: 'Copy path',
            iconSize: 18,
            color: secondaryText,
            icon: const Icon(Icons.copy_rounded),
            onPressed: () {
              Clipboard.setData(ClipboardData(text: path));
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(
                  content: Text('Path copied to clipboard'),
                  duration: Duration(seconds: 1),
                ),
              );
            },
          ),
          IconButton(
            tooltip: 'Delete file',
            iconSize: 18,
            color: errorRed,
            icon: const Icon(Icons.delete_outline_rounded),
            onPressed: () => _confirmDeleteFile(path),
          ),
        ],
      ),
    );
  }
}