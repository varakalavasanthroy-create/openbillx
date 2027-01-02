/// Personal receipts stay in memory. Old responses cannot repopulate a hidden
/// wallet, a previous account's page, or a revoked session.
class WalletWindow {
  static const size = 20;
  int _generation = 0;
  int page = 0;
  bool more = false;
  String query = '';
  List<Map<String, dynamic>> rows = const [];

  void invalidate({bool forgetSearch = false}) {
    _generation++;
    rows = const [];
    more = false;
    if (forgetSearch) {
      query = '';
      page = 0;
    }
  }

  Future<void> refresh(Future<dynamic> Function(String path) read) async {
    invalidate();
    final request = _generation;
    final path = Uri(
      path: '/wallet',
      queryParameters: {
        'q': query,
        'limit': '${size + 1}',
        'offset': '${size * page}',
      },
    );
    final result = await read(path.toString());
    if (request != _generation) return;
    final items = (result as List).cast<Map<String, dynamic>>();
    more = items.length > size;
    rows = items.take(size).toList(growable: false);
  }
}
