import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
void main()=>runApp(const Market());
class Market extends StatelessWidget {
 const Market({super.key});
 @override Widget build(BuildContext context)=>MaterialApp(debugShowCheckedModeBanner:false,title:'Dehqondan Xaridorgacha',theme:ThemeData(colorScheme:ColorScheme.fromSeed(seedColor:Colors.green),useMaterial3:true),home:const Catalog());
}
class Catalog extends StatefulWidget {
 const Catalog({super.key});
 @override State<Catalog> createState()=>_CatalogState();
}
class _CatalogState extends State<Catalog>{
 static const base=String.fromEnvironment('API_URL');
 final search=TextEditingController();
 List<dynamic> items=[]; String message=''; bool busy=false;
 @override void initState(){super.initState();load();}
 @override void dispose(){search.dispose();super.dispose();}
 Future<void> load() async {
 if(busy)return;
 if(base.isEmpty){setState(()=>message='Server manzili hali sozlanmagan.');return;}
 setState((){busy=true;message='';});
 try{final uri=Uri.parse('${base.replaceFirst(RegExp(r"/$"), "")}/products').replace(queryParameters:{'q':search.text});
 if(uri.scheme!='https')throw Exception('HTTPS required');
 final r=await http.get(uri).timeout(const Duration(seconds:15));
 if(r.statusCode!=200)throw Exception('Server error');
 final data=jsonDecode(r.body) as List<dynamic>;
 if(mounted)setState((){items=data;message=items.isEmpty?'Mahsulot topilmadi.':'';});
 }catch(e){if(mounted)setState(()=>message='Serverga ulanib bo‘lmadi. Qayta urinib ko‘ring.');}
 finally{if(mounted)setState(()=>busy=false);}
 }
 @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Dehqondan Xaridorgacha')),body:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
 Text('Yangi va tabiiy mahsulotlar',style:Theme.of(context).textTheme.headlineSmall),const SizedBox(height:8),const Text('Mahsulotlar katalogi • sinov versiyasi'),const SizedBox(height:16),
 TextField(controller:search,onSubmitted:(_)=>load(),decoration:InputDecoration(labelText:'Mahsulot qidirish',border:const OutlineInputBorder(),suffixIcon:IconButton(onPressed:load,icon:const Icon(Icons.search)))),const SizedBox(height:12),
 if(busy)const LinearProgressIndicator(),if(message.isNotEmpty)Text(message),
 Expanded(child:RefreshIndicator(onRefresh:load,child:ListView.builder(physics:const AlwaysScrollableScrollPhysics(),itemCount:items.length,itemBuilder:(context,i){final p=items[i];return Card(child:ListTile(leading:const Icon(Icons.eco,size:36),title:Text('${p['name']}'),subtitle:Text('${p['description']??''}\n${p['quantity']} ${p['unit']} mavjud'),trailing:Text('${p['price']} so‘m/${p['unit']}')));}))),
 const Text('Buyurtma va sotuvchi kabineti keyingi bosqichda qo‘shiladi.')])));
}
