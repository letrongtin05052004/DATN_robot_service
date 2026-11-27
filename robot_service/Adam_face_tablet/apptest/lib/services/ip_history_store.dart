import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Lưu trữ bền vững danh sách địa chỉ IP kết nối gần đây (tối đa 6 mục, mới nhất lên đầu).
/// Dùng Android SharedPreferences qua MethodChannel; tự fallback bộ nhớ RAM khi chạy unit test.
class IpHistoryStore {
  static const int maxItems = 6;
  static const MethodChannel _channel = MethodChannel('adam/ip_history');

  final ValueNotifier<List<String>> recentAddresses =
      ValueNotifier<List<String>>(const <String>[]);
  bool _loaded = false;

  static String? normalizeAddress(String raw, {int defaultPort = 8765}) {
    final clean = raw
        .trim()
        .replaceFirst(RegExp(r'^wss?://', caseSensitive: false), '')
        .replaceFirst(RegExp(r'^https?://', caseSensitive: false), '')
        .replaceAll(RegExp(r'/+$'), '');
    if (clean.isEmpty) return null;
    if (clean.contains(':')) {
      final parts = clean.split(':');
      final host = parts[0].trim();
      final port = int.tryParse(parts.sublist(1).join(':').trim()) ?? defaultPort;
      if (host.isEmpty) return null;
      return '$host:$port';
    }
    return '$clean:$defaultPort';
  }

  Future<void> load() async {
    if (_loaded) return;
    _loaded = true;
    try {
      final raw = await _channel.invokeMethod<String>('get');
      if (raw != null && raw.isNotEmpty) {
        final decoded = jsonDecode(raw);
        if (decoded is List) {
          final items = <String>[];
          for (final item in decoded) {
            final norm = normalizeAddress(item.toString());
            if (norm != null && !items.contains(norm)) {
              items.add(norm);
              if (items.length >= maxItems) break;
            }
          }
          recentAddresses.value = List<String>.unmodifiable(items);
        }
      }
    } catch (_) {
      // MissingPluginException in unit tests or unsupported platform -> keep in-memory
    }
  }

  void record(String rawAddress, {int defaultPort = 8765}) {
    final norm = normalizeAddress(rawAddress, defaultPort: defaultPort);
    if (norm == null) return;
    final next = <String>[
      norm,
      ...recentAddresses.value.where((e) => e != norm),
    ];
    if (next.length > maxItems) {
      next.removeRange(maxItems, next.length);
    }
    recentAddresses.value = List<String>.unmodifiable(next);
    _persist(next);
  }

  void remove(String address) {
    final next = recentAddresses.value.where((e) => e != address).toList();
    recentAddresses.value = List<String>.unmodifiable(next);
    _persist(next);
  }

  Future<void> _persist(List<String> items) async {
    try {
      await _channel.invokeMethod('set', {'value': jsonEncode(items)});
    } catch (_) {
      // Ignore in unit tests
    }
  }

  void dispose() {
    recentAddresses.dispose();
  }
}
