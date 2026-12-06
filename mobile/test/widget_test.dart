import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:dehqondan_xaridorgacha/device_actions.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:dehqondan_xaridorgacha/main.dart';
import 'package:dehqondan_xaridorgacha/api.dart';

class SellerApi extends Api {
  SellerApi() : super('https://example.org');
  @override
  Future<dynamic> request(String method, String path,
      {Object? json, Uint8List? file}) async {
    final data = json as Map;
    final pay = data['kind'] == 'section';
    return {
      'role': 'seller',
      'admin': true,
      'state': null,
      'sections': [
        {'label': 'Komissiya', 'value': 'Komissiya'},
        {'label': 'Buyurtma cheklari', 'value': '/orderpayments'}
      ],
      'cards': [
        if (pay) {'text': 'Qarz: 1 000 so‘m', 'buttons': [], 'media': null}
      ]
    };
  }
}

void main() {
  testWidgets('Kirish va server manzilini sozlash', (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    await tester.pumpWidget(const Market());
    await tester.pumpAndSettle();
    await tester.drag(find.byType(ListView), const Offset(0, -500));
    await tester.pumpAndSettle();
    expect(find.text('Parolni unutdingizmi?'), findsOneWidget);
    expect(find.text('Katalogni ko‘rish'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.settings_outlined));
    await tester.pumpAndSettle();
    expect(find.text('HTTPS manzil'), findsOneWidget);
  });
  testWidgets('Bot tugmasi Telegram mavjud bo‘lmasa HTTPS havolasiga o‘tadi',
      (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    final calls = <MethodCall>[];
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(deviceActions, (call) async {
      calls.add(call);
      return call.method == 'web';
    });
    addTearDown(() => messenger.setMockMethodCallHandler(deviceActions, null));
    await tester.pumpWidget(const Market());
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
        find.text('Avvalgi /mobile kodi bilan kirish'), 250,
        scrollable: find.byType(Scrollable).first);
    await tester.tap(find.text('Avvalgi /mobile kodi bilan kirish'));
    await tester.pumpAndSettle();
    expect(find.text('@$botName'), findsOneWidget);
    expect(find.textContaining('/start'), findsOneWidget);
    expect(find.textContaining('/mobile yuboring'), findsOneWidget);
    final link = find.text('Telegram botga o‘tish');
    await tester.scrollUntilVisible(link.hitTestable(), 160,
        scrollable: find.byType(Scrollable).first);
    await tester.pumpAndSettle();
    await tester.tap(link);
    await tester.pumpAndSettle();
    expect(calls.map((c) => c.method), ['telegram', 'web']);
    expect(calls.last.arguments, botUrl);
    calls.clear();
    await tester.ensureVisible(find.text(botUrl));
    await tester.tap(find.text(botUrl));
    await tester.pumpAndSettle();
    expect(calls.single.method, 'web');
  });
  testWidgets('Bot manzili nusxalanadi', (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    Object? copied;
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') copied = call.arguments['text'];
      return null;
    });
    addTearDown(() =>
        messenger.setMockMethodCallHandler(SystemChannels.platform, null));
    await tester.pumpWidget(const Market());
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
        find.text('Avvalgi /mobile kodi bilan kirish'), 250,
        scrollable: find.byType(Scrollable).first);
    await tester.tap(find.text('Avvalgi /mobile kodi bilan kirish'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byTooltip('Bot manzilini nusxalash'));
    await tester.tap(find.byTooltip('Bot manzilini nusxalash'));
    await tester.pump();
    expect(copied, botUrl);
  });
  testWidgets('Telegram ochilganda brauzerga o‘tilmaydi', (tester) async {
    final calls = <String>[];
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(deviceActions, (call) async {
      calls.add(call.method);
      return true;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(deviceActions, null));
    await openTelegram(preferApp: true);
    expect(calls, ['telegram']);
  });
  testWidgets('PDF chek Android ko‘ruvchisiga asl baytlar bilan beriladi',
      (tester) async {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    MethodCall? observed;
    messenger.setMockMethodCallHandler(deviceActions, (call) async {
      observed = call;
      return null;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(deviceActions, null));
    final bytes = Uint8List.fromList('%PDF-1.7'.codeUnits);
    await openReceipt(bytes);
    expect(observed?.method, 'pdf');
    expect(observed?.arguments, orderedEquals(bytes));
  });
  test('Standart API Railway manziliga ulanadi', () {
    expect(Api(productionApi).uri('/health').toString(),
        'https://dehqondan-android-production.up.railway.app/health');
  });
  testWidgets('Sotuvchi va administrator kabinetlaridan foydalanish',
      (tester) async {
    FlutterSecureStorage.setMockInitialValues({'session': 'test-session'});
    await tester.pumpWidget(MaterialApp(home: MarketHome(client: SellerApi())));
    await tester.pumpAndSettle();
    expect(find.text('Sotuvchi kabineti'), findsOneWidget);
    await tester.tap(find.text('Komissiya'));
    await tester.pumpAndSettle();
    expect(find.text('Qarz: 1 000 so‘m'), findsOneWidget);
    await tester.tap(find.text('Administrator'));
    await tester.pumpAndSettle();
    expect(find.text('Buyurtma cheklari'), findsOneWidget);
  });
  test('API manzilini tekshirish', () {
    expect(Api('https://example.org/').uri('/health').toString(),
        'https://example.org/health');
    expect(() => Api('http://example.org').uri('/health'),
        throwsA(isA<MarketError>()));
  });
}
