import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

/// A failed API call, already phrased for display.
///
/// The UI used to render `e.toString()` straight into the page,
/// which meant users saw text like
/// "SocketException: Connection refused (OS Error: Connection
/// refused, errno = 61), address = 127.0.0.1, port = 8000".
/// `toString()` here returns only [message], so the existing
/// call sites become readable without changing every one.
class ApiException implements Exception {
  const ApiException(
    this.message, {
    this.statusCode,
    this.isConnectionError = false,
    this.isTimeout = false,
  });

  final String message;
  final int? statusCode;
  final bool isConnectionError;
  final bool isTimeout;

  @override
  String toString() => message;
}

class ApiService {
  // ==========================================================
  // BASE URL
  // ==========================================================

  /// Overridable at build time with
  /// `flutter run --dart-define=LDM_API_URL=http://127.0.0.1:9000`.
  static const String baseUrl = String.fromEnvironment(
    'LDM_API_URL',
    defaultValue: 'http://127.0.0.1:8000',
  );

  /// API key overridable at build time or runtime
  static String apiKey = const String.fromEnvironment(
    'LDM_API_KEY',
    defaultValue: '',
  );

  Map<String, String> _buildHeaders() {
    final headers = <String, String>{
      'Accept': 'application/json',
      'Content-Type': 'application/json',
    };
    if (apiKey.isNotEmpty) {
      headers['X-API-Key'] = apiKey;
    }
    return headers;
  }

  // ==========================================================
  // TIMEOUTS
  //
  // Every request used to hang forever. /rag/ask waits on a local
  // LLM and /rag/index re-embeds the whole library, so those two
  // need their own budgets -- but "no timeout at all" leaves the
  // UI spinning with no way back.
  // ==========================================================

  static const Duration defaultTimeout = Duration(seconds: 30);
  static const Duration llmTimeout = Duration(minutes: 5);
  static const Duration indexTimeout = Duration(minutes: 45);

  static const String _unreachable =
      'Cannot reach the LDM backend at $baseUrl. '
      'Start it with: uvicorn backend.main:app --reload';

  ApiException _asApiException(Object error, Duration timeout) {
    if (error is ApiException) {
      return error;
    }

    if (error is TimeoutException) {
      return ApiException(
        'The request took longer than '
        '${timeout.inSeconds}s and was cancelled.',
        isTimeout: true,
      );
    }

    if (error is SocketException ||
        error is http.ClientException ||
        error is HandshakeException) {
      return const ApiException(
        _unreachable,
        isConnectionError: true,
      );
    }

    if (error is FormatException) {
      return const ApiException(
        'The backend returned a malformed response.',
      );
    }

    return ApiException('Unexpected error: $error');
  }

  dynamic _decode(http.Response response, String endpoint) {
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw ApiException(
        'The backend rejected $endpoint '
        '(HTTP ${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }

    if (response.body.isEmpty) {
      throw ApiException('$endpoint returned an empty response.');
    }

    return jsonDecode(response.body);
  }

  // ==========================================================
  // GENERIC GET
  // ==========================================================

  Future<dynamic> _get(
    String endpoint, {
    Duration? timeout,
  }) async {
    final budget = timeout ?? defaultTimeout;

    try {
      final response = await http
          .get(
            Uri.parse('$baseUrl$endpoint'),
            headers: _buildHeaders(),
          )
          .timeout(budget);

      return _decode(response, endpoint);
    } catch (error) {
      throw _asApiException(error, budget);
    }
  }

  // ==========================================================
  // GENERIC POST / DELETE (JSON body)
  // ==========================================================

  Future<dynamic> _send(
    String method,
    String endpoint, {
    Map<String, dynamic>? body,
    Duration? timeout,
  }) async {
    final budget = timeout ?? defaultTimeout;
    final uri = Uri.parse('$baseUrl$endpoint');
    final headers = _buildHeaders();

    final encodedBody = body == null ? null : jsonEncode(body);

    try {
      late Future<http.Response> pending;

      switch (method) {
        case 'POST':
          pending = http.post(uri, headers: headers, body: encodedBody);
          break;
        case 'DELETE':
          pending = http.delete(uri, headers: headers, body: encodedBody);
          break;
        default:
          throw ArgumentError('Unsupported method: $method');
      }

      return _decode(await pending.timeout(budget), endpoint);
    } catch (error) {
      throw _asApiException(error, budget);
    }
  }

  Future<Map<String, dynamic>> _post(
    String endpoint, {
    Map<String, dynamic>? body,
    Duration? timeout,
  }) async {
    final data = await _send(
      'POST',
      endpoint,
      body: body,
      timeout: timeout,
    );

    if (data is! Map) {
      throw ApiException('Invalid response from $endpoint.');
    }

    return Map<String, dynamic>.from(data);
  }

  Future<Map<String, dynamic>> _delete(
    String endpoint, {
    Map<String, dynamic>? body,
  }) async {
    final data = await _send('DELETE', endpoint, body: body);

    if (data is! Map) {
      throw ApiException('Invalid response from $endpoint.');
    }

    return Map<String, dynamic>.from(data);
  }

  // ==========================================================
  // DASHBOARD STATS
  // ==========================================================

  Future<Map<String, dynamic>> getDashboardStats() async {
    final data = await _get('/dashboard/stats');

    if (data is! Map) {
      throw ApiException(
        'Invalid dashboard response.',
      );
    }

    return Map<String, dynamic>.from(data);
  }

  // ==========================================================
  // INDEXED FILE COUNT
  // ==========================================================

  Future<int> getIndexedFileCount() async {
    final data = await _get('/indexed-files');

    if (data is! Map) {
      throw ApiException(
        'Invalid indexed-files response.',
      );
    }

    return int.tryParse(
          data['total']?.toString() ?? '0',
        ) ??
        0;
  }

  // ==========================================================
  // ALL FILES (search, filter, sort, pagination)
  // ==========================================================

  Future<Map<String, dynamic>> getFiles({
    String search = '',
    String extension = '',
    String sortBy = 'modified_at',
    String sortOrder = 'desc',
    int page = 1,
    int pageSize = 50,
  }) async {
    final queryParams = {
      'search': search,
      'extension': extension,
      'sort_by': sortBy,
      'sort_order': sortOrder,
      'page': '$page',
      'page_size': '$pageSize',
    };

    final query = queryParams.entries
        .map(
          (entry) =>
              '${entry.key}=${Uri.encodeQueryComponent(entry.value)}',
        )
        .join('&');

    final data = await _get('/files?$query');

    if (data is! Map) {
      throw ApiException(
        'Invalid files response.',
      );
    }

    return Map<String, dynamic>.from(data);
  }

  // ==========================================================
  // FILE EXTENSIONS (for filter dropdown)
  // ==========================================================

  Future<List<String>> getFileExtensions() async {
    final data = await _get('/files/extensions');

    if (data is! Map) {
      throw ApiException(
        'Invalid extensions response.',
      );
    }

    final extensions = data['extensions'];

    if (extensions is! List) {
      return [];
    }

    return extensions.map((e) => e.toString()).toList();
  }

  // ==========================================================
  // RECENT FILES
  // ==========================================================

  Future<List<Map<String, dynamic>>> getRecentFiles() async {
    final data = await _get('/files/recent');

    if (data is! Map) {
      throw ApiException(
        'Invalid recent-files response.',
      );
    }

    final files = data['files'];

    if (files is! List) {
      return [];
    }

    return files
        .whereType<Map>()
        .map(
          (file) => Map<String, dynamic>.from(file),
        )
        .toList();
  }

  // ==========================================================
  // DUPLICATES
  // ==========================================================

  Future<Map<String, dynamic>> getDuplicates({
    int page = 1,
    int pageSize = 20,
  }) async {
    final data = await _get(
      '/duplicates?page=$page&page_size=$pageSize',
    );

    if (data is! Map) {
      throw ApiException(
        'Invalid duplicates response.',
      );
    }

    return Map<String, dynamic>.from(data);
  }

  // ==========================================================
  // DUPLICATE GROUPS ONLY
  // ==========================================================

  Future<List<Map<String, dynamic>>> getDuplicateGroups() async {
    final data = await getDuplicates();

    final groups = data['duplicate_groups'];

    if (groups is! List) {
      return [];
    }

    return groups
        .whereType<Map>()
        .map(
          (group) => Map<String, dynamic>.from(group),
        )
        .toList();
  }

  // ==========================================================
  // RAG STATS / HEALTH / INDEXING
  // ==========================================================

  Future<Map<String, dynamic>> getRagStats() async {
    final data = await _get('/rag/stats');

    if (data is! Map) {
      throw ApiException('Invalid RAG response.');
    }

    return Map<String, dynamic>.from(data);
  }

  /// Store size plus LM Studio reachability and a `problems` list.
  ///
  /// This is what tells the user *why* asking a question failed --
  /// nothing indexed, LM Studio not running, or MODEL_NAME in .env
  /// not matching the loaded model.
  Future<Map<String, dynamic>> getRagHealth() async {
    final data = await _get('/rag/health');

    if (data is! Map) {
      throw ApiException('Invalid RAG health response.');
    }

    return Map<String, dynamic>.from(data);
  }

  /// Build or rebuild the vector store.
  ///
  /// There was no client method for POST /rag/index at all, so the
  /// UI had no way to create the index it depends on -- if the
  /// store was empty or damaged, every question failed and the
  /// only fix was a manual curl.
  Future<Map<String, dynamic>> ragIndex({
    int? limit,
    bool force = false,
    bool prune = true,
  }) {
    return _post(
      '/rag/index',
      body: {
        if (limit != null) ...{'limit': limit},
        'force': force,
        'prune': prune,
      },
      timeout: indexTimeout,
    );
  }

  // ==========================================================
  // AGENT CHAT (used to generate synthesized RAG Search answers)
  // ==========================================================

  Future<Map<String, dynamic>> chat(String message) async {
    return _post(
      '/chat',
      body: {'message': message},
      timeout: llmTimeout,
    );
  }

  // ==========================================================
  // RAG SEMANTIC SEARCH
  // ==========================================================

  Future<Map<String, dynamic>> ragSearch(
    String query, {
    int topK = 5,
  }) async {
    final data = await _post(
      '/rag/search',
      body: {
        'query': query,
        'top_k': topK,
      },
    );

    return data;
  }

  // ==========================================================
  // RAG ASK (synthesized answer + sources, with conversation memory)
  // ==========================================================

  Future<Map<String, dynamic>> ragAsk(
    String query, {
    String conversationId = 'default',
    int topK = 8,
  }) async {
    return _post(
      '/rag/ask',
      body: {
        'query': query,
        'conversation_id': conversationId,
        'top_k': topK,
      },
      // Generation runs on a local model; 30s is not enough.
      timeout: llmTimeout,
    );
  }

  Future<Map<String, dynamic>> resetRagConversation(
    String conversationId,
  ) async {
    return _post(
      '/rag/ask/reset',
      body: {'conversation_id': conversationId},
    );
  }

  // ==========================================================
  // FOLDERS
  // ==========================================================

  Future<List<Map<String, dynamic>>> getFolders({
    String search = '',
  }) async {
    final query = search.isEmpty
        ? ''
        : '?search=${Uri.encodeQueryComponent(search)}';

    final data = await _get('/folders$query');

    if (data is! Map) {
      throw ApiException('Invalid folders response.');
    }

    final folders = data['folders'];

    if (folders is! List) {
      return [];
    }

    return folders
        .whereType<Map>()
        .map((f) => Map<String, dynamic>.from(f))
        .toList();
  }

  Future<Map<String, dynamic>> getFolderContents(
    String path,
  ) async {
    return _get(
      '/folders/contents?path=${Uri.encodeQueryComponent(path)}',
    ).then((data) {
      if (data is! Map) {
        throw ApiException('Invalid folder contents response.');
      }
      return Map<String, dynamic>.from(data);
    });
  }

  Future<Map<String, dynamic>> createFolder(
    String parentPath,
    String folderName,
  ) {
    return _post(
      '/folders',
      body: {
        'parent_path': parentPath,
        'folder_name': folderName,
      },
    );
  }

  Future<Map<String, dynamic>> deleteFolder(
    String folderPath,
  ) {
    return _delete(
      '/folders',
      body: {'folder_path': folderPath},
    );
  }

  Future<Map<String, dynamic>> renameFolder(
    String folderPath,
    String newName,
  ) {
    return _post(
      '/folders/rename',
      body: {
        'folder_path': folderPath,
        'new_name': newName,
      },
    );
  }

  Future<Map<String, dynamic>> moveFolder(
    String sourcePath,
    String destinationParent,
  ) {
    return _post(
      '/folders/move',
      body: {
        'source_path': sourcePath,
        'destination_parent': destinationParent,
      },
    );
  }

  Future<Map<String, dynamic>> openFolder(
    String folderPath,
  ) {
    return _post(
      '/folders/open',
      body: {'folder_path': folderPath},
    );
  }

  Future<Map<String, dynamic>> openFile(
    String filePath,
  ) {
    return _post(
      '/files/open',
      body: {'file_path': filePath},
    );
  }

  Future<Map<String, dynamic>> deleteFile(
    String filePath,
  ) {
    return _delete(
      '/files',
      body: {'file_path': filePath},
    );
  }

  Future<Map<String, dynamic>> indexFolder(
    String directoryPath,
  ) {
    return _post(
      '/folders/index',
      body: {'directory_path': directoryPath},
    );
  }

  Future<Map<String, dynamic>> syncFolder(
    String directoryPath,
  ) {
    return _post(
      '/folders/sync',
      body: {'directory_path': directoryPath},
    );
  }
}