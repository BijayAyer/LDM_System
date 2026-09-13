import 'package:flutter/material.dart';

import '../pages/files_page.dart';
import '../pages/duplicates_page.dart';
import '../pages/folders_page.dart';
import '../pages/rag_search_page.dart';
import '../services/api_service.dart';

class LdmApp extends StatelessWidget {
  const LdmApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'LDM System',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        fontFamily: 'Inter',
        scaffoldBackgroundColor: const Color(0xFFF6F6FB),
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF6C5DD3),
          brightness: Brightness.light,
        ),
      ),
      home: const LdmHomePage(),
    );
  }
}

class LdmHomePage extends StatefulWidget {
  const LdmHomePage({super.key});

  @override
  State<LdmHomePage> createState() => _LdmHomePageState();
}

class _LdmHomePageState extends State<LdmHomePage> {
  // ============================================================
  // COLORS
  // ============================================================

  static const Color primaryPurple = Color(0xFF6C5DD3);
  static const Color background = Color(0xFFF6F6FB);
  static const Color darkNavy = Color(0xFF1E1B2E);
  static const Color secondaryText = Color(0xFF8A8A9A);
  static const Color successGreen = Color(0xFF45B97C);
  static const Color errorRed = Color(0xFFD9536B);

  // ============================================================
  // API
  // ============================================================

  final ApiService _apiService = ApiService();

  // ============================================================
  // NAVIGATION
  // ============================================================

  int selectedIndex = 0;

  final List<String> menuItems = [
    'Dashboard',
    'Files',
    'Folders',
    'Duplicates',
    'RAG Search',
  ];

  final List<IconData> menuIcons = [
    Icons.dashboard_rounded,
    Icons.insert_drive_file_rounded,
    Icons.folder_rounded,
    Icons.copy_rounded,
    Icons.auto_awesome_rounded,
  ];

  // ============================================================
  // DASHBOARD STATE
  // ============================================================

  int indexedFiles = 0;
  int duplicateGroups = 0;
  int ragVectors = 0;
  bool ragIndexing = false;

  String syncStatus = 'Loading...';

  bool dashboardLoading = true;
  String? dashboardError;

  // ============================================================
  // RECENT FILES STATE
  // ============================================================

  List<Map<String, dynamic>> recentFiles = [];

  bool recentFilesLoading = true;
  String? recentFilesError;

  // ============================================================
  // LIFECYCLE
  // ============================================================

  @override
  void initState() {
    super.initState();
    _loadDashboard();
  }

  // ============================================================
  // LOAD ENTIRE DASHBOARD
  // ============================================================

  Future<void> _loadDashboard() async {
    await Future.wait([
      _loadDashboardStats(),
      _loadRecentFiles(),
    ]);
  }

  // ============================================================
  // LOAD DASHBOARD STATISTICS
  // ============================================================

  Future<void> _loadDashboardStats() async {
    if (!mounted) return;

    setState(() {
      dashboardLoading = true;
      dashboardError = null;
    });

    try {
      final Map<String, dynamic> data =
          await _apiService.getDashboardStats();

      if (!mounted) return;

      setState(() {
        indexedFiles =
            (data['indexed_files'] as num?)?.toInt() ?? 0;

        duplicateGroups =
            (data['duplicate_groups'] as num?)?.toInt() ?? 0;

        ragVectors =
            (data['rag_vectors'] as num?)?.toInt() ?? 0;

        syncStatus =
            data['sync_status']?.toString() ?? 'Unknown';

        dashboardLoading = false;
        dashboardError = null;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        dashboardLoading = false;
        dashboardError = e.toString();
        syncStatus = 'Offline';
      });

      debugPrint(
        'Dashboard loading error: $e',
      );
    }
  }

  // ============================================================
  // LOAD RECENT FILES
  // ============================================================

  Future<void> _loadRecentFiles() async {
    if (!mounted) return;

    setState(() {
      recentFilesLoading = true;
      recentFilesError = null;
    });

    try {
      final List<Map<String, dynamic>> files =
          await _apiService.getRecentFiles();

      if (!mounted) return;

      setState(() {
        recentFiles = files;
        recentFilesLoading = false;
        recentFilesError = null;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        recentFiles = [];
        recentFilesLoading = false;
        recentFilesError = e.toString();
      });

      debugPrint(
        'Recent files loading error: $e',
      );
    }
  }

  // ============================================================
  // REFRESH DASHBOARD
  // ============================================================

  Future<void> _refreshDashboard() async {
    await _loadDashboard();
  }

  // ============================================================
  // BUILD THE RAG KNOWLEDGE BASE
  //
  // The dashboard could report an empty knowledge base but had no
  // way to fill it -- POST /rag/index was unreachable from the UI.
  // ============================================================

  Future<void> _buildRagIndex() async {
    if (ragIndexing) return;

    setState(() => ragIndexing = true);

    String message;
    bool failed = false;

    try {
      final Map<String, dynamic> result = await _apiService.ragIndex();

      if (result['success'] == false) {
        failed = true;
        message = (result['error'] ?? 'Indexing failed.').toString();
      } else {
        final int files =
            int.tryParse(result['files_indexed']?.toString() ?? '0') ?? 0;
        final int chunks =
            int.tryParse(result['chunks_indexed']?.toString() ?? '0') ?? 0;

        message = files == 0
            ? 'Nothing new to index.'
            : 'Indexed $files file(s) into $chunks searchable passage(s).';
      }
    } catch (error) {
      failed = true;
      message = error.toString();
    }

    if (!mounted) return;

    setState(() => ragIndexing = false);

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: failed ? errorRed : successGreen,
        behavior: SnackBarBehavior.floating,
      ),
    );

    await _loadDashboard();
  }

  // ============================================================
  // MAIN BUILD
  // ============================================================

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      body: Row(
        children: [
          _buildSidebar(),
          Expanded(
            child: _buildCurrentPage(),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // PAGE SWITCHER
  // ============================================================

  Widget _buildCurrentPage() {
    switch (selectedIndex) {
      case 0:
        return _buildDashboardPage();

      case 1:
        return const FilesPage();

      case 2:
        return const FoldersPage();

      case 3:
        return const DuplicatesPage();

      case 4:
        return const RagSearchPage();

      default:
        return _buildDashboardPage();
    }
  }

  // ============================================================
  // DASHBOARD PAGE
  // ============================================================

  Widget _buildDashboardPage() {
    return LayoutBuilder(
      builder: (
        BuildContext context,
        BoxConstraints constraints,
      ) {
        return SingleChildScrollView(
          padding: const EdgeInsets.all(32),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildTopBar(),

              const SizedBox(height: 34),

              _buildGreeting(),

              const SizedBox(height: 28),

              _buildStats(),

              const SizedBox(height: 22),

              _buildMainGrid(
                constraints.maxWidth,
              ),
            ],
          ),
        );
      },
    );
  }

  // ============================================================
  // SIDEBAR
  // ============================================================

  Widget _buildSidebar() {
    final bool backendConnected =
        !dashboardLoading && dashboardError == null;

    return Container(
      width: 250,
      color: primaryPurple,
      padding: const EdgeInsets.symmetric(
        horizontal: 18,
        vertical: 24,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ======================================================
          // LOGO
          // ======================================================

          Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: Colors.white.withValues(
                    alpha: 0.18,
                  ),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: const Icon(
                  Icons.folder_special_rounded,
                  color: Colors.white,
                  size: 25,
                ),
              ),

              const SizedBox(width: 12),

              const Expanded(
                child: Text(
                  'LDM System',
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 19,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),


          const SizedBox(height: 42),

          // ======================================================
          // MENU TITLE
          // ======================================================

          const Padding(
            padding: EdgeInsets.only(left: 12),
            child: Text(
              'MAIN MENU',
              style: TextStyle(
                color: Colors.white70,
                fontSize: 11,
                fontWeight: FontWeight.w700,
                letterSpacing: 1.2,
              ),
            ),
          ),

          const SizedBox(height: 12),

          // ======================================================
          // MENU ITEMS
          // ======================================================

          ...List.generate(
            menuItems.length,
            (index) {
              return _buildMenuItem(
                index,
                menuItems[index],
                menuIcons[index],
              );
            },
          ),

          const Spacer(),

          // ======================================================
          // BACKEND STATUS
          // ======================================================

          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: Colors.white.withValues(
                alpha: 0.12,
              ),
              borderRadius: BorderRadius.circular(16),
            ),
            child: Row(
              children: [
                Container(
                  width: 10,
                  height: 10,
                  decoration: BoxDecoration(
                    color: backendConnected
                        ? const Color(0xFF8FE3B1)
                        : const Color(0xFFFF8A9B),
                    shape: BoxShape.circle,
                  ),
                ),

                const SizedBox(width: 10),

                Expanded(
                  child: Column(
                    crossAxisAlignment:
                        CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Backend',
                        style: TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w600,
                          fontSize: 13,
                        ),
                      ),

                      const SizedBox(height: 2),

                      Text(
                        dashboardLoading
                            ? 'Connecting...'
                            : backendConnected
                                ? 'Connected'
                                : 'Disconnected',
                        style: const TextStyle(
                          color: Colors.white70,
                          fontSize: 11,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          const SizedBox(height: 16),

          // ======================================================
          // USER
          // ======================================================

          Container(
            padding: const EdgeInsets.all(10),
            child: Row(
              children: [
                Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(
                      alpha: 0.18,
                    ),
                    shape: BoxShape.circle,
                  ),
                  child: const Center(
                    child: Text(
                      'B',
                      style: TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),

                const SizedBox(width: 10),

                const Expanded(
                  child: Text(
                    'Bijay Ayer',
                    style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),

                const Icon(
                  Icons.more_horiz_rounded,
                  color: Colors.white70,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // MENU ITEM
  // ============================================================

  Widget _buildMenuItem(
    int index,
    String title,
    IconData icon,
  ) {
    final bool selected =
        selectedIndex == index;

    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: () {
        if (selectedIndex == index) {
          return;
        }

        setState(() {
          selectedIndex = index;
        });
      },
      child: Container(
        width: double.infinity,
        margin: const EdgeInsets.only(
          bottom: 7,
        ),
        padding: const EdgeInsets.symmetric(
          horizontal: 13,
          vertical: 12,
        ),
        decoration: BoxDecoration(
          color: selected
              ? Colors.white.withValues(
                  alpha: 0.18,
                )
              : Colors.transparent,
          borderRadius: BorderRadius.circular(13),
        ),
        child: Row(
          children: [
            Icon(
              icon,
              size: 20,
              color: Colors.white,
            ),

            const SizedBox(width: 13),

            Expanded(
              child: Text(
                title,
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 14,
                  fontWeight: selected
                      ? FontWeight.w700
                      : FontWeight.w500,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ============================================================
  // TOP BAR
  // ============================================================

  Widget _buildTopBar() {
    return Row(
      children: [
        Expanded(
          child: Container(
            height: 48,
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(15),
              boxShadow: [
                BoxShadow(
                  color: Colors.black.withValues(
                    alpha: 0.04,
                  ),
                  blurRadius: 20,
                  offset: const Offset(0, 6),
                ),
              ],
            ),
            child: const TextField(
              decoration: InputDecoration(
                hintText:
                    'Search files, folders and documents...',
                hintStyle: TextStyle(
                  color: secondaryText,
                  fontSize: 13,
                ),
                prefixIcon: Icon(
                  Icons.search_rounded,
                  color: secondaryText,
                ),
                border: InputBorder.none,
                contentPadding: EdgeInsets.symmetric(
                  vertical: 14,
                ),
              ),
            ),
          ),
        ),

        const SizedBox(width: 18),

        _iconButton(
          Icons.notifications_none_rounded,
        ),

        const SizedBox(width: 10),

        _iconButton(
          Icons.settings_outlined,
        ),
      ],
    );
  }

  // ============================================================
  // ICON BUTTON
  // ============================================================

  Widget _iconButton(
    IconData icon,
  ) {
    return Container(
      width: 48,
      height: 48,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(15),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(
              alpha: 0.04,
            ),
            blurRadius: 18,
            offset: const Offset(0, 5),
          ),
        ],
      ),
      child: Icon(
        icon,
        color: darkNavy,
        size: 21,
      ),
    );
  }

  // ============================================================
  // GREETING
  // ============================================================

  Widget _buildGreeting() {
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment:
                CrossAxisAlignment.start,
            children: [
              const Text(
                'Good evening, Bijay 👋',
                style: TextStyle(
                  color: darkNavy,
                  fontSize: 30,
                  fontWeight: FontWeight.w800,
                  letterSpacing: -0.8,
                ),
              ),

              const SizedBox(height: 7),

              const Text(
                'Here is what is happening with your local files.',
                style: TextStyle(
                  color: secondaryText,
                  fontSize: 14,
                ),
              ),
            ],
          ),
        ),

        ElevatedButton.icon(
          onPressed: () {
            setState(() {
              selectedIndex = 2;
            });
          },
          icon: const Icon(
            Icons.add_rounded,
            size: 20,
          ),
          label: const Text(
            'Add Folder',
          ),
          style: ElevatedButton.styleFrom(
            backgroundColor: darkNavy,
            foregroundColor: Colors.white,
            elevation: 0,
            padding: const EdgeInsets.symmetric(
              horizontal: 20,
              vertical: 15,
            ),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
            ),
          ),
        ),
      ],
    );
  }

  // ============================================================
  // STATISTICS
  // ============================================================

  Widget _buildStats() {
    if (dashboardLoading) {
      return _card(
        child: const SizedBox(
          height: 86,
          child: Center(
            child: CircularProgressIndicator(
              color: primaryPurple,
            ),
          ),
        ),
      );
    }

    if (dashboardError != null) {
      return _card(
        child: Row(
          children: [
            const Icon(
              Icons.error_outline_rounded,
              color: errorRed,
            ),

            const SizedBox(width: 12),

            // The real reason was captured in dashboardError and then
            // thrown away in favour of a generic sentence, so an HTTP
            // 500 or a malformed response looked identical to the
            // backend being down.
            Expanded(
              child: Text(
                dashboardError!,
                style: const TextStyle(
                  color: darkNavy,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),

            TextButton(
              onPressed: _refreshDashboard,
              child: const Text(
                'Retry',
              ),
            ),
          ],
        ),
      );
    }

    return LayoutBuilder(
      builder: (
        context,
        constraints,
      ) {
        final List<Widget> cards = [
          _statCard(
            icon: Icons.folder_rounded,
            title: 'Indexed Files',
            value: indexedFiles.toString(),
            subtitle: 'Files in database',
          ),

          _statCard(
            icon: Icons.auto_awesome_rounded,
            title: 'RAG Vectors',
            value: ragVectors.toString(),
            subtitle: 'Indexed vectors',
          ),

          _statCard(
            icon: Icons.copy_rounded,
            title: 'Duplicate Groups',
            value: duplicateGroups.toString(),
            subtitle: 'Groups detected',
          ),

          _statCard(
            icon: Icons.sync_rounded,
            title: 'Sync Status',
            value: syncStatus,
            subtitle: 'Filesystem status',
            valueColor:
                syncStatus.toLowerCase() == 'ready'
                    ? successGreen
                    : errorRed,
          ),
        ];

        if (constraints.maxWidth < 900) {
          return GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics:
                const NeverScrollableScrollPhysics(),
            crossAxisSpacing: 18,
            mainAxisSpacing: 18,
            childAspectRatio: 2.5,
            children: cards,
          );
        }

        return Row(
          children: [
            Expanded(
              child: cards[0],
            ),

            const SizedBox(width: 18),

            Expanded(
              child: cards[1],
            ),

            const SizedBox(width: 18),

            Expanded(
              child: cards[2],
            ),

            const SizedBox(width: 18),

            Expanded(
              child: cards[3],
            ),
          ],
        );
      },
    );
  }

  // ============================================================
  // STAT CARD
  // ============================================================

  Widget _statCard({
    required IconData icon,
    required String title,
    required String value,
    required String subtitle,
    Color? valueColor,
  }) {
    return _card(
      child: Row(
        children: [
          Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(
              color: primaryPurple.withValues(
                alpha: 0.10,
              ),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Icon(
              icon,
              color: primaryPurple,
              size: 22,
            ),
          ),

          const SizedBox(width: 14),

          Expanded(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              alignment: Alignment.centerLeft,
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      color: secondaryText,
                      fontSize: 12,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    value,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: valueColor ?? darkNavy,
                      fontSize: 20,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  if (subtitle.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(
                      subtitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: secondaryText,
                        fontSize: 10,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // MAIN DASHBOARD GRID
  // ============================================================

  Widget _buildMainGrid(
    double width,
  ) {
    if (width < 850) {
      return Column(
        children: [
          _buildRecentFiles(),

          const SizedBox(height: 20),

          _buildRagCard(),

          const SizedBox(height: 20),

          _buildDuplicateCard(),

          const SizedBox(height: 20),

          _buildQuickActions(),
        ],
      );
    }

    return Row(
      crossAxisAlignment:
          CrossAxisAlignment.start,
      children: [
        Expanded(
          flex: 2,
          child: Column(
            children: [
              _buildRecentFiles(),

              const SizedBox(height: 20),

              _buildQuickActions(),
            ],
          ),
        ),

        const SizedBox(width: 20),

        Expanded(
          child: Column(
            children: [
              _buildRagCard(),

              const SizedBox(height: 20),

              _buildDuplicateCard(),
            ],
          ),
        ),
      ],
    );
  }

  // ============================================================
  // RECENT FILES
  // ============================================================

  Widget _buildRecentFiles() {
    return _card(
      child: Column(
        crossAxisAlignment:
            CrossAxisAlignment.start,
        children: [
          _sectionHeader(
            'Recent Files',
            'View all',
            onTap: () {
              setState(() {
                selectedIndex = 1;
              });
            },
          ),

          const SizedBox(height: 18),

          if (recentFilesLoading)
            const SizedBox(
              height: 180,
              child: Center(
                child: CircularProgressIndicator(
                  color: primaryPurple,
                ),
              ),
            )
          else if (recentFilesError != null)
            _buildRecentFilesError()
          else if (recentFiles.isEmpty)
            _buildEmptyRecentFiles()
          else
            ...recentFiles.map(
              _buildBackendFileRow,
            ),
        ],
      ),
    );
  }

  // ============================================================
  // BACKEND FILE ROW
  // ============================================================

  Widget _buildBackendFileRow(
    Map<String, dynamic> file,
  ) {
    final String name =
        file['name']?.toString() ??
        'Unknown file';

    final String extension =
        file['extension']
                ?.toString()
                .toLowerCase() ??
            '';

    final dynamic sizeValue =
        file['size'];

    final int sizeBytes =
        sizeValue is num
            ? sizeValue.toInt()
            : int.tryParse(
                  sizeValue?.toString() ??
                      '',
                ) ??
                0;

    final String type =
        extension.isNotEmpty
            ? extension
                .replaceFirst('.', '')
                .toUpperCase()
            : 'FILE';

    final _FileVisual visual =
        _getFileVisual(
      extension,
    );

    return _fileRow(
      visual.icon,
      name,
      '$type • ${_formatFileSize(sizeBytes)}',
      visual.background,
      visual.iconColor,
    );
  }

  // ============================================================
  // FILE SIZE FORMATTER
  // ============================================================

  String _formatFileSize(
    int bytes,
  ) {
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

  // ============================================================
  // FILE VISUAL
  // ============================================================

  _FileVisual _getFileVisual(
    String extension,
  ) {
    switch (extension) {
      case '.pdf':
        return const _FileVisual(
          icon: Icons.picture_as_pdf_rounded,
          background: Color(0xFFFFE8EC),
          iconColor: Color(0xFFE45B70),
        );

      case '.py':
      case '.dart':
      case '.js':
      case '.ts':
      case '.java':
      case '.c':
      case '.cpp':
      case '.html':
      case '.css':
      case '.json':
        return const _FileVisual(
          icon: Icons.code_rounded,
          background: Color(0xFFEDE9FF),
          iconColor: primaryPurple,
        );

      case '.csv':
      case '.xlsx':
      case '.xls':
        return const _FileVisual(
          icon: Icons.table_chart_rounded,
          background: Color(0xFFE5F7EE),
          iconColor: successGreen,
        );

      case '.txt':
      case '.md':
      case '.doc':
      case '.docx':
        return const _FileVisual(
          icon: Icons.description_rounded,
          background: Color(0xFFFFF3DD),
          iconColor: Color(0xFFE3A23B),
        );

      case '.jpg':
      case '.jpeg':
      case '.png':
      case '.gif':
      case '.webp':
        return const _FileVisual(
          icon: Icons.image_rounded,
          background: Color(0xFFE8F0FF),
          iconColor: Color(0xFF5B82E4),
        );

      case '.mp4':
      case '.mov':
      case '.avi':
      case '.mkv':
        return const _FileVisual(
          icon: Icons.video_file_rounded,
          background: Color(0xFFEDE9FF),
          iconColor: primaryPurple,
        );

      case '.zip':
      case '.rar':
      case '.7z':
        return const _FileVisual(
          icon: Icons.archive_rounded,
          background: Color(0xFFFFF3DD),
          iconColor: Color(0xFFE3A23B),
        );

      default:
        return const _FileVisual(
          icon: Icons.insert_drive_file_rounded,
          background: Color(0xFFF0F0F5),
          iconColor: secondaryText,
        );
    }
  }

  // ============================================================
  // FILE ROW
  // ============================================================

  Widget _fileRow(
    IconData icon,
    String name,
    String metadata,
    Color iconBackground,
    Color iconColor,
  ) {
    return Padding(
      padding: const EdgeInsets.only(
        bottom: 12,
      ),
      child: Row(
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: iconBackground,
              borderRadius:
                  BorderRadius.circular(12),
            ),
            child: Icon(
              icon,
              color: iconColor,
              size: 20,
            ),
          ),

          const SizedBox(width: 12),

          Expanded(
            child: Column(
              crossAxisAlignment:
                  CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  maxLines: 1,
                  overflow:
                      TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: darkNavy,
                    fontSize: 13,
                    fontWeight:
                        FontWeight.w600,
                  ),
                ),

                const SizedBox(height: 3),

                Text(
                  metadata,
                  style: const TextStyle(
                    color: secondaryText,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),

          const Icon(
            Icons.more_horiz_rounded,
            color: secondaryText,
          ),
        ],
      ),
    );
  }

  // ============================================================
  // RECENT FILE ERROR
  // ============================================================

  Widget _buildRecentFilesError() {
    return Row(
      children: [
        const Icon(
          Icons.error_outline_rounded,
          color: errorRed,
        ),

        const SizedBox(width: 10),

        const Expanded(
          child: Text(
            'Unable to load recent files.',
            style: TextStyle(
              color: darkNavy,
              fontSize: 12,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),

        TextButton(
          onPressed: _loadRecentFiles,
          child: const Text(
            'Retry',
          ),
        ),
      ],
    );
  }

  // ============================================================
  // EMPTY RECENT FILES
  // ============================================================

  Widget _buildEmptyRecentFiles() {
    return const SizedBox(
      height: 150,
      child: Center(
        child: Column(
          mainAxisAlignment:
              MainAxisAlignment.center,
          children: [
            Icon(
              Icons.folder_open_rounded,
              size: 38,
              color: secondaryText,
            ),

            SizedBox(height: 10),

            Text(
              'No indexed files found.',
              style: TextStyle(
                color: secondaryText,
                fontSize: 12,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ============================================================
  // RAG CARD
  // ============================================================

  Widget _buildRagCard() {
    final bool ragAvailable =
        ragVectors > 0;

    return _card(
      child: Column(
        crossAxisAlignment:
            CrossAxisAlignment.start,
        children: [
          _sectionHeader(
            'RAG Knowledge Base',
            'Manage',
          ),

          const SizedBox(height: 20),

          Row(
            children: [
              Container(
                width: 92,
                height: 92,
                decoration: BoxDecoration(
                  color: primaryPurple.withValues(
                    alpha: 0.10,
                  ),
                  shape: BoxShape.circle,
                ),
                child: Column(
                  mainAxisAlignment:
                      MainAxisAlignment.center,
                  children: [
                    Text(
                      ragVectors.toString(),
                      style: const TextStyle(
                        color: darkNavy,
                        fontWeight:
                            FontWeight.w800,
                        fontSize: 17,
                      ),
                    ),

                    const SizedBox(height: 2),

                    const Text(
                      'vectors',
                      style: TextStyle(
                        color: secondaryText,
                        fontSize: 9,
                      ),
                    ),
                  ],
                ),
              ),

              const SizedBox(width: 18),

              Expanded(
                child: Column(
                  crossAxisAlignment:
                      CrossAxisAlignment.start,
                  children: [
                    Text(
                      ragAvailable
                          ? 'Knowledge indexed'
                          : 'Knowledge base empty',
                      style: const TextStyle(
                        color: darkNavy,
                        fontWeight:
                            FontWeight.w700,
                        fontSize: 14,
                      ),
                    ),

                    const SizedBox(height: 7),

                    Text(
                      ragAvailable
                          ? '$ragVectors vectors are available for semantic search.'
                          : 'No RAG vectors are currently indexed.',
                      style: const TextStyle(
                        color: secondaryText,
                        fontSize: 11,
                        height: 1.5,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),

          const SizedBox(height: 20),

          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              // "No RAG vectors are currently indexed." used to be a
              // dead end -- the only action offered was refreshing a
              // dashboard that would keep saying the same thing.
              onPressed: ragIndexing
                  ? null
                  : (ragAvailable ? _refreshDashboard : _buildRagIndex),
              icon: ragIndexing
                  ? const SizedBox(
                      width: 15,
                      height: 15,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        valueColor:
                            AlwaysStoppedAnimation(Colors.white),
                      ),
                    )
                  : Icon(
                      ragAvailable
                          ? Icons.refresh_rounded
                          : Icons.bolt_rounded,
                      size: 17,
                    ),
              label: Text(
                ragIndexing
                    ? 'Building index...'
                    : (ragAvailable
                        ? 'Refresh Dashboard'
                        : 'Build knowledge base'),
              ),
              style:
                  ElevatedButton.styleFrom(
                backgroundColor:
                    primaryPurple,
                foregroundColor:
                    Colors.white,
                disabledBackgroundColor:
                    primaryPurple.withValues(alpha: 0.45),
                elevation: 0,
                padding:
                    const EdgeInsets.symmetric(
                  vertical: 13,
                ),
                shape:
                    RoundedRectangleBorder(
                  borderRadius:
                      BorderRadius.circular(13),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // DUPLICATE CARD
  // ============================================================

  Widget _buildDuplicateCard() {
    return _card(
      child: Column(
        crossAxisAlignment:
            CrossAxisAlignment.start,
        children: [
          _sectionHeader(
            'Duplicate Files',
            'View all',
            onTap: () {
              setState(() {
                selectedIndex = 3;
              });
            },
          ),

          const SizedBox(height: 15),

          if (dashboardLoading)
            const SizedBox(
              height: 110,
              child: Center(
                child: CircularProgressIndicator(
                  color: primaryPurple,
                ),
              ),
            )
          else if (duplicateGroups == 0)
            const Padding(
              padding: EdgeInsets.symmetric(
                vertical: 25,
              ),
              child: Center(
                child: Column(
                  children: [
                    Icon(
                      Icons.check_circle_outline_rounded,
                      color: successGreen,
                      size: 38,
                    ),

                    SizedBox(height: 10),

                    Text(
                      'No duplicate groups found.',
                      style: TextStyle(
                        color: secondaryText,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            )
          else
            Padding(
              padding:
                  const EdgeInsets.symmetric(
                vertical: 20,
              ),
              child: Center(
                child: Column(
                  children: [
                    const Icon(
                      Icons.copy_rounded,
                      color: errorRed,
                      size: 38,
                    ),

                    const SizedBox(height: 10),

                    Text(
                      '$duplicateGroups duplicate groups detected.',
                      textAlign:
                          TextAlign.center,
                      style: const TextStyle(
                        color: darkNavy,
                        fontSize: 13,
                        fontWeight:
                            FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            ),

          const SizedBox(height: 8),

          Container(
            padding:
                const EdgeInsets.symmetric(
              horizontal: 12,
              vertical: 8,
            ),
            decoration: BoxDecoration(
              color: duplicateGroups > 0
                  ? const Color(0xFFFFE8EC)
                  : const Color(0xFFE5F7EE),
              borderRadius:
                  BorderRadius.circular(20),
            ),
            child: Text(
              '$duplicateGroups groups detected',
              style: TextStyle(
                color: duplicateGroups > 0
                    ? errorRed
                    : successGreen,
                fontSize: 11,
                fontWeight:
                    FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ============================================================
  // QUICK ACTIONS
  // ============================================================

  Widget _buildQuickActions() {
    return _card(
      child: Column(
        crossAxisAlignment:
            CrossAxisAlignment.start,
        children: [
          const Text(
            'Quick Actions',
            style: TextStyle(
              color: darkNavy,
              fontSize: 16,
              fontWeight: FontWeight.w800,
            ),
          ),

          const SizedBox(height: 16),

          Row(
            children: [
              Expanded(
                child: _quickAction(
                  Icons.folder_open_rounded,
                  'Browse Files',
                  onTap: () {
                    setState(() {
                      selectedIndex = 1;
                    });
                  },
                ),
              ),

              const SizedBox(width: 12),

              Expanded(
                child: _quickAction(
                  Icons.search_rounded,
                  'RAG Search',
                  onTap: () {
                    setState(() {
                      selectedIndex = 4;
                    });
                  },
                ),
              ),

              const SizedBox(width: 12),

              Expanded(
                child: _quickAction(
                  Icons.copy_all_rounded,
                  'Find Duplicates',
                  onTap: () {
                    setState(() {
                      selectedIndex = 3;
                    });
                  },
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  // ============================================================
  // QUICK ACTION
  // ============================================================

  Widget _quickAction(
    IconData icon,
    String title, {
    VoidCallback? onTap,
  }) {
    return InkWell(
      borderRadius:
          BorderRadius.circular(14),
      onTap: onTap,
      child: Container(
        padding:
            const EdgeInsets.symmetric(
          horizontal: 12,
          vertical: 15,
        ),
        decoration: BoxDecoration(
          color: background,
          borderRadius:
              BorderRadius.circular(14),
        ),
        child: Column(
          children: [
            Icon(
              icon,
              color: primaryPurple,
              size: 23,
            ),

            const SizedBox(height: 8),

            Text(
              title,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: darkNavy,
                fontSize: 11,
                fontWeight:
                    FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ============================================================
  // COMMON CARD
  // ============================================================

  Widget _card({
    required Widget child,
  }) {
    return Container(
      width: double.infinity,
      padding:
          const EdgeInsets.all(22),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius:
            BorderRadius.circular(20),
        boxShadow: [
          BoxShadow(
            color:
                Colors.black.withValues(
              alpha: 0.045,
            ),
            blurRadius: 28,
            offset:
                const Offset(0, 8),
          ),
        ],
      ),
      child: child,
    );
  }

  // ============================================================
  // SECTION HEADER
  // ============================================================

  Widget _sectionHeader(
    String title,
    String action, {
    VoidCallback? onTap,
  }) {
    return Row(
      children: [
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              color: darkNavy,
              fontSize: 16,
              fontWeight: FontWeight.w800,
            ),
          ),
        ),

        if (onTap != null)
          TextButton(
            onPressed: onTap,
            style: TextButton.styleFrom(
              padding: EdgeInsets.zero,
              minimumSize: Size.zero,
              tapTargetSize:
                  MaterialTapTargetSize
                      .shrinkWrap,
            ),
            child: Text(
              action,
              style: const TextStyle(
                color: primaryPurple,
                fontSize: 11,
                fontWeight:
                    FontWeight.w700,
              ),
            ),
          )
        else
          Text(
            action,
            style: const TextStyle(
              color: primaryPurple,
              fontSize: 11,
              fontWeight:
                  FontWeight.w700,
            ),
          ),
      ],
    );
  }
}

// ================================================================
// FILE VISUAL MODEL
// ================================================================

class _FileVisual {
  final IconData icon;
  final Color background;
  final Color iconColor;

  const _FileVisual({
    required this.icon,
    required this.background,
    required this.iconColor,
  });
}