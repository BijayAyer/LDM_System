import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/api_service.dart';

class RagSearchPage extends StatefulWidget {
  const RagSearchPage({super.key});

  @override
  State<RagSearchPage> createState() => _RagSearchPageState();
}

class _RagSearchPageState extends State<RagSearchPage> {
  // ============================================================
  // COLORS (matches the rest of the app)
  // ============================================================

  static const Color primaryPurple = Color(0xFF6C5DD3);
  static const Color background = Color(0xFFF6F6FB);
  static const Color darkNavy = Color(0xFF1E1B2E);
  static const Color secondaryText = Color(0xFF8A8A9A);
  static const Color successGreen = Color(0xFF45B97C);
  static const Color warningAmber = Color(0xFFE0A526);
  static const Color errorRed = Color(0xFFD9536B);

  // ============================================================
  // STATE
  // ============================================================

  final ApiService _apiService = ApiService();
  final TextEditingController _queryController = TextEditingController();
  final FocusNode _queryFocusNode = FocusNode();

  bool _loading = false;
  bool _hasSearched = false;
  String? _error;
  String? _answer;
  String _lastQuery = '';
  List<Map<String, dynamic>> _results = [];
  final Set<String> _openingPaths = {};
  String _conversationId = _newConversationId();
  int _turnCount = 0;

  // Store + local-model readiness. Without this the page could only
  // report "I couldn't generate an answer" after the fact, with no
  // hint that the real cause was an empty index or LM Studio not
  // running.
  List<String> _problems = [];
  bool _storeEmpty = false;
  bool _indexing = false;
  String? _indexMessage;

  static String _newConversationId() {
    return 'rag_${DateTime.now().microsecondsSinceEpoch}';
  }

  static const List<String> _sampleQuestions = [
    'What does this project do?',
    'Summarize the onboarding steps',
    'Find anything about pricing',
  ];

  @override
  void initState() {
    super.initState();
    _loadHealth();
  }

  @override
  void dispose() {
    _queryController.dispose();
    _queryFocusNode.dispose();
    super.dispose();
  }

  // ============================================================
  // READINESS
  // ============================================================

  Future<void> _loadHealth() async {
    List<String> problems = [];
    bool storeEmpty = false;

    try {
      final Map<String, dynamic> health = await _apiService.getRagHealth();

      final raw = health['problems'];

      if (raw is List) {
        problems = raw.map((p) => p.toString()).toList();
      }

      final store = health['store'];

      if (store is Map) {
        storeEmpty =
            (int.tryParse(store['vectors']?.toString() ?? '0') ?? 0) == 0;
      }
    } on ApiException catch (error) {
      problems = [error.message];
    } catch (error) {
      problems = ['Could not check RAG status: $error'];
    }

    if (!mounted) return;

    setState(() {
      _problems = problems;
      _storeEmpty = storeEmpty;
    });
  }

  /// Builds (or rebuilds) the vector store.
  ///
  /// POST /rag/index had no client method at all, so an empty or
  /// damaged store could only be repaired from a terminal.
  Future<void> _buildIndex({bool force = false}) async {
    if (_indexing) return;

    setState(() {
      _indexing = true;
      _indexMessage = null;
    });

    String message;

    try {
      final Map<String, dynamic> result = await _apiService.ragIndex(
        force: force,
      );

      if (result['success'] == false) {
        message = (result['error'] ?? 'Indexing failed.').toString();
      } else {
        final int files =
            int.tryParse(result['files_indexed']?.toString() ?? '0') ?? 0;
        final int chunks =
            int.tryParse(result['chunks_indexed']?.toString() ?? '0') ?? 0;

        message = files == 0
            ? 'Nothing new to index.'
            : 'Indexed $files file(s), $chunks passage(s).';
      }
    } on ApiException catch (error) {
      message = error.message;
    } catch (error) {
      message = 'Indexing failed: $error';
    }

    if (!mounted) return;

    setState(() {
      _indexing = false;
      _indexMessage = message;
    });

    await _loadHealth();
  }

  // ============================================================
  // SEARCH
  // ============================================================

  Future<void> _runSearch([String? overrideQuery]) async {
    // Enter on the text field had no guard, so holding it down fired
    // overlapping /rag/ask calls against the same conversation_id --
    // each one appending turns and racing to set the answer.
    if (_loading) return;

    final String query = (overrideQuery ?? _queryController.text).trim();

    if (query.isEmpty) return;

    if (overrideQuery != null) {
      _queryController.text = overrideQuery;
      _queryController.selection = TextSelection.fromPosition(
        TextPosition(offset: overrideQuery.length),
      );
    }

    setState(() {
      _loading = true;
      _error = null;
      _hasSearched = true;
      _lastQuery = query;
    });

    String? answerText;
    String? answerError;
    List<Map<String, dynamic>> sources = [];

    // One round trip: retrieval + grounded answer generation +
    // conversation memory, all handled server-side by /rag/ask.
    // This talks to the local model directly (no agent tool-
    // calling round trip), which keeps both latency and the
    // per-request token cost low.
    try {
      final Map<String, dynamic> data = await _apiService.ragAsk(
        query,
        conversationId: _conversationId,
      );

      if (data['success'] == false) {
        answerError = (data['error'] ?? 'Search failed.').toString();
      } else {
        answerText = (data['answer'] ?? '').toString().trim();

        if (answerText.isEmpty) {
          answerError = 'The assistant did not return an answer.';
          answerText = null;
        }

        final List<dynamic> rawSources =
            (data['sources'] is List) ? data['sources'] as List : [];

        sources = rawSources
            .whereType<Map>()
            .map((r) => Map<String, dynamic>.from(r))
            .toList();
      }
    } on ApiException catch (error) {
      // ApiException.toString() is already a readable sentence; the
      // page used to print raw SocketException text at the user.
      answerError = error.message;
    } catch (e) {
      answerError = e.toString();
    }

    if (!mounted) return;

    setState(() {
      _loading = false;
      _answer = answerText;
      _error = answerText == null ? (answerError ?? 'Search failed.') : null;
      _results = sources;
      if (answerText != null) _turnCount++;
    });

    // A failure is usually one of the causes /rag/health can name
    // (nothing indexed, LM Studio down, wrong MODEL_NAME), so pull
    // the diagnosis in rather than leaving the user guessing.
    if (answerText == null) {
      await _loadHealth();
    }
  }

  /// Starts a fresh conversation: clears history server-side and
  /// resets the on-screen state, so the next question isn't
  /// answered with unrelated earlier context.
  Future<void> _startNewConversation() async {
    final String previousId = _conversationId;

    setState(() {
      _conversationId = _newConversationId();
      _turnCount = 0;
      _queryController.clear();
      _hasSearched = false;
      _answer = null;
      _results = [];
      _error = null;
      _lastQuery = '';
    });

    _queryFocusNode.requestFocus();

    try {
      await _apiService.resetRagConversation(previousId);
    } catch (_) {
      // Best-effort — the new conversationId already means the
      // old history won't be reused even if this call fails.
    }
  }

  // ============================================================
  // OPEN SOURCE FILE
  // ============================================================

  Future<void> _openSourceFile(String filePath) async {
    if (filePath.isEmpty || _openingPaths.contains(filePath)) return;

    setState(() => _openingPaths.add(filePath));

    String? errorMessage;

    try {
      final Map<String, dynamic> result = await _apiService.openFile(
        filePath,
      );

      if (result['success'] != true) {
        errorMessage = (result['error'] ?? 'Could not open file.')
            .toString();
      }
    } on ApiException catch (error) {
      errorMessage = error.message;
    } catch (e) {
      errorMessage = e.toString();
    }

    if (!mounted) return;

    setState(() => _openingPaths.remove(filePath));

    if (errorMessage != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(errorMessage),
          backgroundColor: errorRed,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  void _clearSearch() {
    setState(() {
      _queryController.clear();
      _hasSearched = false;
      _answer = null;
      _results = [];
      _error = null;
      _lastQuery = '';
    });
    _queryFocusNode.requestFocus();
  }

  // ============================================================
  // BUILD
  // ============================================================

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(32),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildHeader(),
          const SizedBox(height: 30),
          if (_problems.isNotEmpty || _indexMessage != null) ...[
            _buildReadinessBanner(),
            const SizedBox(height: 18),
          ],
          _buildSearchCard(),
          const SizedBox(height: 26),
          _buildBody(),
        ],
      ),
    );
  }

  // ============================================================
  // HEADER
  // ============================================================

  Widget _buildHeader() {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: 52,
          height: 52,
          decoration: BoxDecoration(
            color: primaryPurple.withValues(alpha: 0.10),
            borderRadius: BorderRadius.circular(15),
          ),
          child: const Icon(
            Icons.auto_awesome_rounded,
            color: primaryPurple,
            size: 26,
          ),
        ),
        const SizedBox(width: 16),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Text(
                    'RAG Search',
                    style: TextStyle(
                      color: darkNavy,
                      fontSize: 30,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  if (_turnCount > 0) ...[
                    const SizedBox(width: 10),
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: _buildConversationBadge(),
                    ),
                  ],
                ],
              ),
              const SizedBox(height: 4),
              const Text(
                'Ask a question and get a synthesized answer, backed by '
                'your indexed documents.',
                style: TextStyle(
                  color: secondaryText,
                  fontSize: 13,
                ),
              ),
            ],
          ),
        ),
        if (_turnCount > 0) ...[
          const SizedBox(width: 12),
          _buildNewConversationButton(),
        ],
      ],
    );
  }

  Widget _buildConversationBadge() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: successGreen.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        _turnCount == 1 ? '1 question asked' : '$_turnCount questions asked',
        style: const TextStyle(
          color: successGreen,
          fontSize: 11,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }

  Widget _buildNewConversationButton() {
    return TextButton.icon(
      onPressed: _loading ? null : _startNewConversation,
      style: TextButton.styleFrom(
        foregroundColor: primaryPurple,
        backgroundColor: primaryPurple.withValues(alpha: 0.08),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(13),
        ),
      ),
      icon: const Icon(Icons.refresh_rounded, size: 16),
      label: const Text(
        'New conversation',
        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
      ),
    );
  }

  // ============================================================
  // READINESS BANNER
  //
  // Reports the two things that actually stop RAG from working --
  // an empty index, or LM Studio not running / loading a different
  // model than MODEL_NAME in .env -- and offers the fix inline.
  // ============================================================

  Widget _buildReadinessBanner() {
    final bool warning = _problems.isNotEmpty;

    final Color accent = warning ? warningAmber : successGreen;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.09),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: accent.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            warning
                ? Icons.warning_amber_rounded
                : Icons.check_circle_outline_rounded,
            color: accent,
            size: 20,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  warning
                      ? 'RAG search is not fully ready'
                      : 'Indexing finished',
                  style: TextStyle(
                    color: darkNavy,
                    fontSize: 13,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 6),
                for (final problem in _problems)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 3),
                    child: Text(
                      '• $problem',
                      style: const TextStyle(
                        color: darkNavy,
                        fontSize: 12,
                        height: 1.45,
                      ),
                    ),
                  ),
                if (_indexMessage != null)
                  Text(
                    _indexMessage!,
                    style: const TextStyle(
                      color: secondaryText,
                      fontSize: 12,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Column(
            children: [
              _buildIndexButton(),
              const SizedBox(height: 4),
              TextButton(
                onPressed: _indexing ? null : _loadHealth,
                style: TextButton.styleFrom(
                  foregroundColor: secondaryText,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  minimumSize: const Size(0, 28),
                ),
                child: const Text(
                  'Re-check',
                  style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildIndexButton() {
    return ElevatedButton.icon(
      onPressed: _indexing ? null : () => _buildIndex(),
      style: ElevatedButton.styleFrom(
        backgroundColor: primaryPurple,
        foregroundColor: Colors.white,
        disabledBackgroundColor: primaryPurple.withValues(alpha: 0.4),
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
        ),
      ),
      icon: _indexing
          ? const SizedBox(
              width: 13,
              height: 13,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                valueColor: AlwaysStoppedAnimation(Colors.white),
              ),
            )
          : const Icon(Icons.bolt_rounded, size: 15),
      label: Text(
        _indexing
            ? 'Indexing...'
            : (_storeEmpty ? 'Build index' : 'Update index'),
        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
      ),
    );
  }

  // ============================================================
  // SEARCH CARD
  // ============================================================

  Widget _buildSearchCard() {
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Container(
                  height: 52,
                  decoration: BoxDecoration(
                    color: background,
                    borderRadius: BorderRadius.circular(15),
                    border: Border.all(
                      color: primaryPurple.withValues(alpha: 0.15),
                    ),
                  ),
                  child: TextField(
                    controller: _queryController,
                    focusNode: _queryFocusNode,
                    textInputAction: TextInputAction.search,
                    onSubmitted: (_) => _runSearch(),
                    style: const TextStyle(
                      color: darkNavy,
                      fontSize: 14,
                    ),
                    decoration: InputDecoration(
                      hintText:
                          'Ask a question about your documents...',
                      hintStyle: const TextStyle(
                        color: secondaryText,
                        fontSize: 13,
                      ),
                      prefixIcon: const Icon(
                        Icons.search_rounded,
                        color: secondaryText,
                      ),
                      suffixIcon: _queryController.text.isNotEmpty
                          ? IconButton(
                              icon: const Icon(
                                Icons.close_rounded,
                                color: secondaryText,
                                size: 19,
                              ),
                              onPressed: _clearSearch,
                            )
                          : null,
                      border: InputBorder.none,
                      contentPadding: const EdgeInsets.symmetric(
                        vertical: 14,
                      ),
                    ),
                    onChanged: (_) => setState(() {}),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              _buildAskButton(),
            ],
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: _sampleQuestions
                .map(
                  (q) => _suggestionChip(q),
                )
                .toList(),
          ),
        ],
      ),
    );
  }

  Widget _buildAskButton() {
    return SizedBox(
      height: 52,
      child: ElevatedButton(
        onPressed: _loading ? null : () => _runSearch(),
        style: ElevatedButton.styleFrom(
          backgroundColor: primaryPurple,
          foregroundColor: Colors.white,
          disabledBackgroundColor: primaryPurple.withValues(alpha: 0.5),
          elevation: 0,
          padding: const EdgeInsets.symmetric(horizontal: 24),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(15),
          ),
        ),
        child: _loading
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(
                  strokeWidth: 2.4,
                  valueColor: AlwaysStoppedAnimation(Colors.white),
                ),
              )
            : const Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.arrow_upward_rounded, size: 18),
                  SizedBox(width: 6),
                  Text(
                    'Ask',
                    style: TextStyle(
                      fontWeight: FontWeight.w700,
                      fontSize: 14,
                    ),
                  ),
                ],
              ),
      ),
    );
  }

  Widget _suggestionChip(String label) {
    return GestureDetector(
      onTap: _loading ? null : () => _runSearch(label),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        decoration: BoxDecoration(
          color: primaryPurple.withValues(alpha: 0.08),
          borderRadius: BorderRadius.circular(20),
        ),
        child: Text(
          label,
          style: const TextStyle(
            color: primaryPurple,
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
    );
  }

  // ============================================================
  // BODY (empty / loading / error / results)
  // ============================================================

  Widget _buildBody() {
    final bool hasPreviousContent = _answer != null || _results.isNotEmpty;

    if (_loading && !hasPreviousContent) {
      return _buildStatusCard(
        icon: Icons.hourglass_top_rounded,
        iconColor: primaryPurple,
        title: 'Reading your documents...',
        subtitle: 'Generating an answer, this can take a few seconds.',
        showSpinner: true,
      );
    }

    if (!_hasSearched) {
      return _buildStatusCard(
        icon: Icons.travel_explore_rounded,
        iconColor: primaryPurple,
        title: 'Ask anything about your documents',
        subtitle:
            'Your question is answered directly, using the content of '
            'your indexed files.',
      );
    }

    final List<Widget> sections = [];

    if (_loading) {
      sections.add(_buildRetryingBanner());
      sections.add(const SizedBox(height: 14));
    }

    if (_answer != null) {
      sections.add(_buildAnswerCard(_answer!));
    } else if (_error != null && !_loading) {
      sections.add(
        _buildStatusCard(
          icon: Icons.error_outline_rounded,
          iconColor: errorRed,
          title: 'Couldn\'t generate an answer',
          subtitle: _error!,
          action: TextButton(
            onPressed: () => _runSearch(_lastQuery),
            child: const Text(
              'Try again',
              style: TextStyle(
                color: primaryPurple,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ),
      );
    }

    if (_results.isNotEmpty) {
      if (sections.isNotEmpty) sections.add(const SizedBox(height: 22));
      sections.add(_buildSourcesSection());
    } else if (_answer != null && !_loading) {
      // Reachable case: generation succeeded but retrieval matched
      // nothing, so there are no passages to cite. The previous
      // condition here (_answer == null && _error == null) could
      // never be true -- _error is always set when _answer is null.
      if (sections.isNotEmpty) sections.add(const SizedBox(height: 22));
      sections.add(
        _buildStatusCard(
          icon: Icons.search_off_rounded,
          iconColor: secondaryText,
          title: 'No supporting passages',
          subtitle: _storeEmpty
              ? 'Nothing is indexed yet, so there was nothing to search. '
                  'Build the index and ask again.'
              : 'Try rephrasing your question, or name the file directly '
                  '(for example "what is in NID.pdf").',
          action: _storeEmpty ? _buildIndexButton() : null,
        ),
      );
    }

    final Widget content = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: sections,
    );

    return AnimatedOpacity(
      duration: const Duration(milliseconds: 200),
      opacity: _loading ? 0.55 : 1.0,
      child: content,
    );
  }

  // ============================================================
  // ANSWER CARD (synthesized, formatted response from the agent)
  // ============================================================

  Widget _buildAnswerCard(String answer) {
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 34,
                height: 34,
                decoration: BoxDecoration(
                  color: primaryPurple.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: const Icon(
                  Icons.auto_awesome_rounded,
                  color: primaryPurple,
                  size: 17,
                ),
              ),
              const SizedBox(width: 10),
              const Text(
                'Answer',
                style: TextStyle(
                  color: darkNavy,
                  fontSize: 13,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          _FormattedText(
            text: answer,
            baseStyle: const TextStyle(
              color: darkNavy,
              fontSize: 14,
              height: 1.6,
            ),
            bulletColor: primaryPurple,
          ),
        ],
      ),
    );
  }

  // ============================================================
  // SOURCES SECTION (supporting passages)
  // ============================================================

  Widget _buildSourcesSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(bottom: 12, left: 4),
          child: Text(
            'Sources',
            style: const TextStyle(
              color: secondaryText,
              fontSize: 12,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
        ..._results.map(_buildResultCard),
      ],
    );
  }

  Widget _buildRetryingBanner() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: primaryPurple.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          const SizedBox(
            width: 15,
            height: 15,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              valueColor: AlwaysStoppedAnimation(primaryPurple),
            ),
          ),
          const SizedBox(width: 10),
          const Text(
            'Getting a fresh answer...',
            style: TextStyle(
              color: primaryPurple,
              fontSize: 12,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStatusCard({
    required IconData icon,
    required Color iconColor,
    required String title,
    required String subtitle,
    bool showSpinner = false,
    Widget? action,
  }) {
    return _card(
      child: Center(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 40),
          child: Column(
            children: [
              if (showSpinner)
                SizedBox(
                  width: 46,
                  height: 46,
                  child: CircularProgressIndicator(
                    strokeWidth: 3,
                    valueColor: AlwaysStoppedAnimation(iconColor),
                  ),
                )
              else
                Icon(icon, size: 46, color: iconColor),
              const SizedBox(height: 18),
              Text(
                title,
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: darkNavy,
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                subtitle,
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: secondaryText,
                  fontSize: 13,
                ),
              ),
              if (action != null) ...[
                const SizedBox(height: 6),
                action,
              ],
            ],
          ),
        ),
      ),
    );
  }

  // ============================================================
  // RESULT CARD
  // ============================================================

  Widget _buildResultCard(Map<String, dynamic> result) {
    final String fileName = (result['file_name'] ?? '').toString();
    final String filePath = (result['file_path'] ?? '').toString();
    final String text = (result['text'] ?? '').toString();
    final num? score = result['score'] is num ? result['score'] as num : null;

    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: _card(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 38,
                  height: 38,
                  decoration: BoxDecoration(
                    color: primaryPurple.withValues(alpha: 0.10),
                    borderRadius: BorderRadius.circular(11),
                  ),
                  child: const Icon(
                    Icons.description_rounded,
                    color: primaryPurple,
                    size: 19,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        fileName.isNotEmpty ? fileName : 'Unknown file',
                        style: const TextStyle(
                          color: darkNavy,
                          fontSize: 13,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      if (filePath.isNotEmpty)
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                filePath,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: secondaryText,
                                  fontSize: 11,
                                ),
                              ),
                            ),
                            const SizedBox(width: 4),
                            _CopyPathButton(path: filePath),
                          ],
                        ),
                    ],
                  ),
                ),
                if (score != null) ...[
                  _buildScoreBadge(score),
                  const SizedBox(width: 8),
                ],
                if (filePath.isNotEmpty) _buildOpenButton(filePath),
              ],
            ),
            const SizedBox(height: 14),
            Text(
              text.isNotEmpty ? text : 'No preview available.',
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: secondaryText,
                fontSize: 12,
                height: 1.5,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildScoreBadge(num score) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: successGreen.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        score.toStringAsFixed(2),
        style: const TextStyle(
          color: successGreen,
          fontSize: 11,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }

  Widget _buildOpenButton(String filePath) {
    final bool opening = _openingPaths.contains(filePath);

    return Tooltip(
      message: 'Open file',
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: opening ? null : () => _openSourceFile(filePath),
        child: Container(
          width: 32,
          height: 32,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: primaryPurple.withValues(alpha: 0.08),
            borderRadius: BorderRadius.circular(10),
          ),
          child: opening
              ? const SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    valueColor: AlwaysStoppedAnimation(primaryPurple),
                  ),
                )
              : const Icon(
                  Icons.open_in_new_rounded,
                  color: primaryPurple,
                  size: 16,
                ),
        ),
      ),
    );
  }

  // ============================================================
  // COMMON CARD
  // ============================================================

  Widget _card({required Widget child}) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.045),
            blurRadius: 28,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: child,
    );
  }
}

// ================================================================
// FORMATTED TEXT
//
// Lightweight renderer for the agent's answer text: turns "- " /
// "1. " / "# " / "**bold**" markdown-style markup into real
// bullets, numbered lists, headers, and bold spans — without
// pulling in an external markdown package.
// ================================================================

class _FormattedText extends StatelessWidget {
  final String text;
  final TextStyle baseStyle;
  final Color bulletColor;

  const _FormattedText({
    required this.text,
    required this.baseStyle,
    required this.bulletColor,
  });

  static final RegExp _bulletPattern = RegExp(r'^[-*•]\s+(.*)');
  static final RegExp _numberedPattern = RegExp(r'^(\d+)[.)]\s+(.*)');
  static final RegExp _headerPattern = RegExp(r'^#{1,6}\s+(.*)');

  // Matches absolute Unix paths (/a/b/c.ext) or Windows paths
  // (C:\a\b\c.ext) so a copy button can be attached to any line
  // where the agent lists a file location.
  static final RegExp _pathPattern = RegExp(
    r'(?:[A-Za-z]:\\(?:[^\s\\]+\\)*[^\s\\]+\.[A-Za-z0-9]+)'
    r'|(?:/(?:[^\s/]+/)*[^\s/]+\.[A-Za-z0-9]+)',
  );

  @override
  Widget build(BuildContext context) {
    final List<String> lines = text.split('\n');
    final List<Widget> blocks = [];
    final List<String> paragraphBuffer = [];

    void flushParagraph() {
      if (paragraphBuffer.isEmpty) return;

      final String paragraph = paragraphBuffer.join(' ').trim();
      paragraphBuffer.clear();

      if (paragraph.isEmpty) return;

      blocks.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: _lineWithOptionalCopy(paragraph, baseStyle, context),
        ),
      );
    }

    for (final rawLine in lines) {
      final String trimmed = rawLine.trim();

      if (trimmed.isEmpty) {
        flushParagraph();
        continue;
      }

      final RegExpMatch? bulletMatch = _bulletPattern.firstMatch(trimmed);
      if (bulletMatch != null) {
        flushParagraph();
        blocks.add(_bulletLine(bulletMatch.group(1) ?? '', context));
        continue;
      }

      final RegExpMatch? numberedMatch = _numberedPattern.firstMatch(trimmed);
      if (numberedMatch != null) {
        flushParagraph();
        blocks.add(
          _numberedLine(
            numberedMatch.group(1) ?? '',
            numberedMatch.group(2) ?? '',
            context,
          ),
        );
        continue;
      }

      final RegExpMatch? headerMatch = _headerPattern.firstMatch(trimmed);
      if (headerMatch != null) {
        flushParagraph();
        blocks.add(
          Padding(
            padding: const EdgeInsets.only(bottom: 8, top: 2),
            child: Text(
              headerMatch.group(1) ?? '',
              style: baseStyle.copyWith(
                fontWeight: FontWeight.w800,
                fontSize: (baseStyle.fontSize ?? 14) + 2,
              ),
            ),
          ),
        );
        continue;
      }

      paragraphBuffer.add(trimmed);
    }

    flushParagraph();

    if (blocks.isEmpty) {
      blocks.add(_RichLine(text: text.trim(), baseStyle: baseStyle));
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: blocks,
    );
  }

  Widget _bulletLine(String content, BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 7, right: 10),
            child: Container(
              width: 5,
              height: 5,
              decoration: BoxDecoration(
                color: bulletColor,
                shape: BoxShape.circle,
              ),
            ),
          ),
          Expanded(
            child: _lineWithOptionalCopy(content, baseStyle, context),
          ),
        ],
      ),
    );
  }

  Widget _numberedLine(String number, String content, BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 24,
            child: Text(
              '$number.',
              style: baseStyle.copyWith(
                fontWeight: FontWeight.w700,
                color: bulletColor,
              ),
            ),
          ),
          Expanded(
            child: _lineWithOptionalCopy(content, baseStyle, context),
          ),
        ],
      ),
    );
  }

  /// Renders a line of text, and — if it contains a recognizable file
  /// path — appends a small copy button after it so the user can grab
  /// the exact path (e.g. to disambiguate "which test.pdf?") without
  /// having to select the text by hand.
  Widget _lineWithOptionalCopy(
    String content,
    TextStyle style,
    BuildContext context,
  ) {
    final RegExpMatch? match = _pathPattern.firstMatch(content);

    if (match == null) {
      return _RichLine(text: content, baseStyle: style);
    }

    final String path = match.group(0) ?? '';

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(child: _RichLine(text: content, baseStyle: style)),
        const SizedBox(width: 6),
        Padding(
          padding: const EdgeInsets.only(top: 1),
          child: _CopyPathButton(path: path),
        ),
      ],
    );
  }
}

// ================================================================
// COPY PATH BUTTON
//
// Small inline icon button shown next to any answer line that
// contains a file path. Copies the path to the clipboard and
// confirms with a snackbar.
// ================================================================

class _CopyPathButton extends StatelessWidget {
  final String path;

  const _CopyPathButton({required this.path});

  static const Color _primaryPurple = Color(0xFF6C5DD3);

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: 'Copy path',
      child: InkWell(
        borderRadius: BorderRadius.circular(6),
        onTap: () async {
          await Clipboard.setData(ClipboardData(text: path));

          if (!context.mounted) return;

          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text('Path copied to clipboard'),
              backgroundColor: _primaryPurple,
              behavior: SnackBarBehavior.floating,
              duration: Duration(seconds: 2),
            ),
          );
        },
        child: Padding(
          padding: const EdgeInsets.all(3),
          child: Icon(
            Icons.copy_rounded,
            size: 14,
            color: _primaryPurple.withValues(alpha: 0.65),
          ),
        ),
      ),
    );
  }
}

// ================================================================
// RICH LINE
//
// Renders a single line of text, turning **bold** markers into
// real bold spans.
// ================================================================

class _RichLine extends StatelessWidget {
  final String text;
  final TextStyle baseStyle;

  const _RichLine({
    required this.text,
    required this.baseStyle,
  });

  static final RegExp _boldPattern = RegExp(r'\*\*(.+?)\*\*');

  @override
  Widget build(BuildContext context) {
    final List<TextSpan> spans = [];
    int cursor = 0;

    for (final RegExpMatch match in _boldPattern.allMatches(text)) {
      if (match.start > cursor) {
        spans.add(TextSpan(text: text.substring(cursor, match.start)));
      }

      spans.add(
        TextSpan(
          text: match.group(1),
          style: const TextStyle(fontWeight: FontWeight.w800),
        ),
      );

      cursor = match.end;
    }

    if (cursor < text.length) {
      spans.add(TextSpan(text: text.substring(cursor)));
    }

    return RichText(
      text: TextSpan(style: baseStyle, children: spans),
    );
  }
}