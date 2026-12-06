import 'dart:convert';
import 'dart:typed_data';
import 'package:http/http.dart' as http;

const productionApi = 'https://dehqondan-android-production.up.railway.app';

class MarketError implements Exception {
  final String message;
  final int status;
  MarketError(this.message, [this.status = 0]);
  @override
  String toString() => message;
}

class Api {
  String base;
  String token = '';
  Api(this.base);

  Uri uri(String path) {
    final url = Uri.tryParse(base.trim());
    if (url == null ||
        url.scheme != 'https' ||
        url.host.isEmpty ||
        url.userInfo.isNotEmpty ||
        url.hasQuery ||
        url.hasFragment) {
      throw MarketError('Sozlamalarda serverning HTTPS manzilini kiriting.');
    }
    return Uri.parse('${base.trim().replaceFirst(RegExp(r"/+$"), "")}$path');
  }

  Map<String, String> get headers =>
      {if (token.isNotEmpty) 'Authorization': 'Bearer $token'};

  Future<dynamic> request(String method, String path,
      {Object? json, Uint8List? file}) async {
    final req = http.Request(method, uri(path))..headers.addAll(headers);
    if (file != null) {
      req.headers['Content-Type'] = 'application/octet-stream';
      req.bodyBytes = file;
    } else if (json != null) {
      req.headers['Content-Type'] = 'application/json';
      req.bodyBytes = utf8.encode(jsonEncode(json));
    }
    final response = await req
        .send()
        .then(http.Response.fromStream)
        .timeout(const Duration(seconds: 60));
    if (response.statusCode >= 400) {
      final body = utf8.decode(response.bodyBytes, allowMalformed: true);
      String? detail;
      try {
        detail = jsonDecode(body)['detail'] as String?;
      } catch (_) {}
      throw MarketError(
          detail ?? 'Server so‘rovni bajara olmadi.', response.statusCode);
    }
    if (path.startsWith('/media/')) return response.bodyBytes;
    return jsonDecode(utf8.decode(response.bodyBytes));
  }
}
