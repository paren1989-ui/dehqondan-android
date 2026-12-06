import 'dart:io';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter/services.dart';
import 'device_actions.dart';
import 'api.dart';
import 'account_form.dart';

void main() => runApp(const Market());
const green = Color(0xff14583f);
const pale = Color(0xfff3f8f3);
const storage = FlutterSecureStorage();
typedef Data = Map<String, dynamic>;

class Market extends StatelessWidget {
  const Market({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
      title: 'Dehqondan Xaridorgacha',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
          useMaterial3: true,
          colorScheme: ColorScheme.fromSeed(seedColor: green, primary: green),
          scaffoldBackgroundColor: pale,
          appBarTheme: const AppBarTheme(backgroundColor: pale),
          inputDecorationTheme: const InputDecorationTheme(
              filled: true,
              fillColor: Colors.white,
              border: OutlineInputBorder(
                  borderRadius: BorderRadius.all(Radius.circular(16))))),
      home: const MarketHome());
}

class MarketHome extends StatefulWidget {
  final Api? client;
  const MarketHome({super.key, this.client});
  @override
  State<MarketHome> createState() => _MarketHomeState();
}

class _MarketHomeState extends State<MarketHome> {
  late final api = widget.client ?? Api(productionApi);
  final input = TextEditingController();
  Data view = {};
  List<dynamic> catalog = [];
  String category = '';
  String title = 'Kabinet', error = '';
  bool busy = true, guest = false;
  int page = 0;
  bool get signed => api.token.isNotEmpty;
  String? get step => view['state'] as String?;
  List<dynamic> get links => view['sections'] ?? [];
  String get cabinet => switch (view['role']) {
        'seller' => 'Sotuvchi kabineti',
        'business' => 'Biznes kabineti',
        'buyer' => 'Xaridor kabineti',
        _ => 'Ro‘yxatdan o‘tish'
      };
  @override
  void initState() {
    super.initState();
    restore();
  }

  @override
  void dispose() {
    input.dispose();
    super.dispose();
  }

  Future<void> restore() async {
    await run(() async {
      api.base = await storage.read(key: 'server') ?? api.base;
      api.token = await storage.read(key: 'session') ?? '';
      if (signed) await perform('home');
    });
  }

  Future<void> run(Future<void> Function() operation) async {
    if (!mounted) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      await operation();
    } catch (e) {
      if (e is MarketError && e.status == 401 && signed) {
        api.token = '';
        view = {};
        page = 0;
        await storage.delete(key: 'session');
      }
      error = e is MarketError
          ? e.message
          : 'Ulanishda xatolik. Internet va server manzilini tekshiring.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> perform(String kind, [String value = '']) async {
    view = await api
        .request('POST', '/action', json: {'kind': kind, 'value': value});
    input.clear();
  }

  Future<void> openSection(Data section) => run(() async {
        await perform('section', section['value']);
        title = section['label'];
        page = 1;
      });
  Future<void> login() => run(() async {
        final result = await api
            .request('POST', '/session', json: {'code': input.text.trim()});
        api.token = result['token'];
        await storage.write(key: 'session', value: api.token);
        input.clear();
        guest = false;
        page = 0;
        await perform('home');
      });
  Future<void> guestSearch() => run(() async {
        catalog = await api.request('GET',
            '/products?q=${Uri.encodeQueryComponent(input.text)}&category=${Uri.encodeQueryComponent(category)}');
        guest = true;
      });
  Future<void> configure() async {
    final controller = TextEditingController(text: api.base);
    final endpoint = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('Server manzili'),
                content: TextField(
                    controller: controller,
                    keyboardType: TextInputType.url,
                    decoration:
                        const InputDecoration(labelText: 'HTTPS manzil')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('Bekor qilish')),
                  FilledButton(
                      onPressed: () =>
                          Navigator.pop(ctx, controller.text.trim()),
                      child: const Text('Saqlash'))
                ]));
    if (endpoint != null)
      await run(() async {
        Api(endpoint).uri('/health');
        await storage.write(key: 'server', value: endpoint);
        api.base = endpoint;
      });
  }

  Future<void> attach() => run(() async {
        final receipt =
            const {'Pay:receipt', 'OrderPay:receipt'}.contains(step);
        final result = await FilePicker.platform.pickFiles(
            type: FileType.custom,
            allowedExtensions: ['jpg', 'jpeg', 'png', if (receipt) 'pdf']);
        if (result == null) return;
        final item = result.files.single;
        if (item.size > 8 * 1024 * 1024 || item.path == null)
          throw MarketError('8 MB gacha bo‘lgan fayl tanlang.');
        final data = await File(item.path!).readAsBytes();
        view = await api.request('POST', '/attachment', file: data);
        input.clear();
      });
  Future<void> openPdf(String key) => run(() async {
        final bytes = await api.request('GET', '/media/$key');
        try {
          await openReceipt(bytes);
        } on PlatformException catch (e) {
          throw MarketError(e.message ?? 'PDF chekni ochib bo‘lmadi.');
        }
      });
  Future<void> visitBot(bool preferApp) async {
    try {
      await openTelegram(preferApp: preferApp);
    } on PlatformException {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text(
                'Havolani ochib bo‘lmadi. Uni nusxalab brauzerga kiriting.')));
    }
  }

  Future<void> home() => run(() async {
        await perform('home');
        page = 0;
      });
  Widget banner(String label, String sub) => Container(
      padding: const EdgeInsets.all(22),
      decoration:
          BoxDecoration(color: green, borderRadius: BorderRadius.circular(24)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Icon(Icons.eco_outlined, color: Color(0xffcce89a), size: 30),
        const SizedBox(height: 14),
        Text(label,
            style: const TextStyle(
                color: Colors.white,
                fontSize: 26,
                fontWeight: FontWeight.w700)),
        if (sub.isNotEmpty)
          Text(sub,
              style: const TextStyle(color: Color(0xffdef0dc), height: 1.5))
      ]));
  Widget field(String label, VoidCallback send, {TextInputType? keyboard}) =>
      TextField(
          controller: input,
          keyboardType: keyboard,
          onSubmitted: (_) => send(),
          decoration: InputDecoration(
              labelText: label,
              suffixIcon: IconButton(
                  icon: const Icon(Icons.arrow_forward), onPressed: send)));
  Widget sheet(Widget child) => Container(
      margin: const EdgeInsets.only(top: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xffdfe9de))),
      child: child);
  Widget card(Data data) {
    final media = data['media'];
    return sheet(
        Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (media != null && media['kind'] == 'photo')
        ClipRRect(
            borderRadius: BorderRadius.circular(14),
            child: Image.network(api.uri('/media/${media['key']}').toString(),
                headers: api.headers,
                height: 200,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) =>
                    const Text('Rasmni yuklab bo‘lmadi.'))),
      if (media != null && media['kind'] == 'document')
        OutlinedButton.icon(
            onPressed: () => openPdf(media['key']),
            icon: const Icon(Icons.picture_as_pdf),
            label: const Text('To‘lov chekini ochish')),
      if ((data['text'] ?? '').isNotEmpty)
        Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: SelectableText(data['text'],
                style: const TextStyle(height: 1.45, fontSize: 16))),
      Wrap(spacing: 7, runSpacing: 4, children: [
        for (final b in data['buttons'] ?? [])
          OutlinedButton(
              onPressed: () => run(() => perform(b['kind'], b['value'])),
              child: Text(b['label']))
      ])
    ]));
  }

  List<Widget> workflow() {
    final upload = const {'Pay:receipt', 'OrderPay:receipt'}.contains(step) ||
        step == 'AddP:photo';
    final choiceOnly = [
      'Reg:phone',
      'Edit:phone',
      'Reg:role',
      'Reg:biz_type',
      'Edit:biz_type'
    ].contains(step);
    return [
      for (final c in view['cards'] ?? []) card(c),
      if (upload)
        FilledButton.icon(
            onPressed: attach,
            icon: const Icon(Icons.attach_file),
            label: Text(const {'Pay:receipt', 'OrderPay:receipt'}.contains(step)
                ? 'Chek tanlash · JPG, PNG, PDF'
                : 'Mahsulot rasmini tanlash')),
      if (step != null && !upload && !choiceOnly)
        Padding(
            padding: const EdgeInsets.only(top: 12),
            child: field(
                'Javobingiz', () => run(() => perform('text', input.text)),
                keyboard: RegExp(r':(qty|price|amount)$').hasMatch(step!)
                    ? const TextInputType.numberWithOptions(decimal: true)
                    : TextInputType.text)),
      if (step != null)
        TextButton(onPressed: home, child: const Text('Bosh sahifaga qaytish'))
    ];
  }

  Widget shortcuts(bool admin) {
    final items =
        links.where((x) => x['value'].toString().startsWith('/') == admin);
    return LayoutBuilder(builder: (context, constraints) {
      final columns = constraints.maxWidth > 680
          ? 3
          : constraints.maxWidth < 290
              ? 1
              : 2;
      final width = (constraints.maxWidth - 10 * (columns - 1)) / columns;
      return Wrap(spacing: 10, runSpacing: 10, children: [
        for (final item in items)
          SizedBox(
              width: width,
              child: Material(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(18),
                  child: InkWell(
                      borderRadius: BorderRadius.circular(18),
                      onTap: () => openSection(item),
                      child: Padding(
                          padding: const EdgeInsets.all(15),
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Icon(
                                    admin
                                        ? Icons.admin_panel_settings_outlined
                                        : Icons.storefront_outlined,
                                    color: green),
                                const SizedBox(height: 10),
                                Text(item['label'],
                                    style: const TextStyle(
                                        fontSize: 15,
                                        fontWeight: FontWeight.w600))
                              ])))))
      ]);
    });
  }

  List<Widget> body() {
    if (!signed && guest)
      return [
        banner('Mahsulotlar', 'Dehqonlardan yangi takliflar'),
        field('Mahsulot qidirish', guestSearch),
        DropdownButtonFormField<String>(
            value: category,
            decoration: const InputDecoration(labelText: 'Toifa'),
            items: [
              for (final item in [
                '',
                'Sabzavot',
                'Meva',
                'Don',
                'Sut mahsulotlari',
                'Go‘sht',
                'Boshqa'
              ])
                DropdownMenuItem(
                    value: item,
                    child: Text(item.isEmpty ? 'Barcha toifalar' : item))
            ],
            onChanged: (v) {
              category = v ?? '';
              guestSearch();
            }),
        if (catalog.isEmpty) const Text('Mahsulot topilmadi.'),
        for (final p in catalog)
          sheet(ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.eco, color: green),
              title: Text(p['name']),
              subtitle: Text(
                  "${p['description'] ?? ''}\n${p['quantity']} ${p['unit']} mavjud"),
              trailing: Text("${p['price']} so‘m")))
      ];
    if (!signed)
      return [
        banner('Dehqondan\nXaridorgacha',
            'Mahsulotni bevosita dehqondan xarid qiling.'),
        AccountForm(
            key: ValueKey(api.base),
            api: api,
            onLogin: (token, remember) async {
              api.token = token;
              if (remember) {
                await storage.write(key: 'session', value: token);
              } else {
                await storage.delete(key: 'session');
              }
              await home();
            }),
        ExpansionTile(
            title: const Text('Avvalgi /mobile kodi bilan kirish'),
            children: [
              sheet(Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(children: [
                      const Expanded(
                          child: SelectableText('@$botName',
                              style: TextStyle(
                                  color: green, fontWeight: FontWeight.w700))),
                      IconButton(
                          tooltip: 'Bot manzilini nusxalash',
                          icon: const Icon(Icons.copy_outlined),
                          onPressed: () async {
                            await Clipboard.setData(
                                const ClipboardData(text: botUrl));
                            if (mounted)
                              ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(
                                      content:
                                          Text('Bot havolasi nusxalandi.')));
                          })
                    ]),
                    Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton(
                            onPressed: () => visitBot(false),
                            child: const Text(botUrl,
                                style: TextStyle(
                                    decoration: TextDecoration.underline)))),
                    const Text(
                        '1. Yangi foydalanuvchi bo‘lsangiz, botga /start yuboring va ro‘yxatdan o‘ting.'),
                    const SizedBox(height: 6),
                    const Text(
                        '2. /mobile yuboring va o‘z kontaktingizni tasdiqlang.'),
                    const SizedBox(height: 6),
                    const Text(
                        '3. Bot bergan bir martalik kodni 5 daqiqa ichida quyidagi maydonga kiriting.'),
                    const SizedBox(height: 12),
                    FilledButton.tonalIcon(
                        onPressed: () => visitBot(true),
                        icon: const Icon(Icons.send_outlined),
                        label: const Text('Telegram botga o‘tish')),
                  ])),
              field('Bir martalik kod', login),
              FilledButton(
                  onPressed: login, child: const Text('Kod bilan kirish')),
            ]),
        OutlinedButton(
            onPressed: () {
              input.clear();
              guestSearch();
            },
            child: const Text('Katalogni ko‘rish'))
      ];
    if (page == 1 || (step != null && page != 2))
      return [banner(page == 1 ? title : cabinet, ''), ...workflow()];
    final admin = page == 2;
    return [
      banner(admin ? 'Administrator kabineti' : cabinet,
          admin ? 'Savdo va to‘lovlar nazorati' : 'Dehqondan Xaridorgacha'),
      shortcuts(admin),
      if (links.isEmpty)
        FilledButton(onPressed: home, child: const Text('Ro‘yxatdan o‘tish'))
    ];
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(
          title: const Text('Dehqondan Xaridorgacha',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          leading: page != 0 || guest
              ? IconButton(
                  icon: const Icon(Icons.arrow_back),
                  onPressed: busy
                      ? null
                      : () {
                          if (guest) {
                            setState(() {
                              guest = false;
                              input.clear();
                            });
                          } else {
                            home();
                          }
                        })
              : null,
          actions: [
            IconButton(
                icon: Icon(signed ? Icons.logout : Icons.settings_outlined),
                tooltip: signed ? 'Chiqish' : 'Server manzili',
                onPressed: busy
                    ? null
                    : () {
                        if (!signed) {
                          configure();
                          return;
                        }
                        run(() async {
                          await api.request('DELETE', '/session');
                          await storage.delete(key: 'session');
                          api.token = '';
                          view = {};
                          page = 0;
                          input.clear();
                        });
                      })
          ]),
      body: SafeArea(
          child: AbsorbPointer(
              absorbing: busy,
              child: ListView(
                  padding: const EdgeInsets.fromLTRB(18, 8, 18, 28),
                  children: [
                    if (busy) const LinearProgressIndicator(),
                    if (error.isNotEmpty)
                      sheet(Text(error,
                          style: const TextStyle(color: Colors.red))),
                    for (final widget in body())
                      Padding(
                          padding: const EdgeInsets.only(bottom: 10),
                          child: widget)
                  ]))),
      bottomNavigationBar: signed && view['admin'] == true
          ? NavigationBar(
              selectedIndex: page == 2 ? 1 : 0,
              onDestinationSelected: busy
                  ? null
                  : (i) => run(() async {
                        await perform('home');
                        page = i == 1 ? 2 : 0;
                      }),
              destinations: const [
                  NavigationDestination(
                      icon: Icon(Icons.storefront), label: 'Kabinet'),
                  NavigationDestination(
                      icon: Icon(Icons.admin_panel_settings_outlined),
                      label: 'Administrator')
                ])
          : null);
}
