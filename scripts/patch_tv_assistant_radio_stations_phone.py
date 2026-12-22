#!/usr/bin/env python3
"""Phone-side searchable radio stations, add/remove and select actions."""
from __future__ import annotations
import json
import sys
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve()
manager=ROOT/"lib/services/adb_package_manager.dart"
screen=ROOT/"lib/screens/frame_radio_stations_screen.dart"
test=ROOT/"test/launcher_look_test.dart"

api=r'''  Future<FrameRadioSnapshot> frameRadioSnapshot(TvDevice device) async {
    final adb=AdbClient.open(host:device.ipAddress,port:device.port);
    try {
      await adb.connect();
      final settings=await adb.shell('content query --uri content://$launcherPkg.state/settings');
      final rows=await adb.shell('content query --uri content://$launcherPkg.state/radioStations');
      final values=<String,String>{};
      for(final m in RegExp(r'key=(\w+), value=(.*)$',multiLine:true).allMatches(settings)){
        values[m.group(1)!]=m.group(2)!.trim();
      }
      Map<String,dynamic> catalog={'custom':<dynamic>[],'hidden':<dynamic>[]};
      final encoded=values['radioCatalog']??'';
      if(encoded.isNotEmpty){
        try{
          final value=jsonDecode(utf8.decode(base64Url.decode(base64Url.normalize(encoded))));
          if(value is Map<String,dynamic>)catalog=value;
        }catch(e){AppLog.error('radio catalog decode',e);}
      }
      String decoded(String value){try{return Uri.decodeComponent(value);}catch(_){return value;}}
      final stations=<FrameRadioStation>[];
      final pattern=RegExp(r'index=(\d+), name=([^,]+), url=([^,]+), custom=(\d+)');
      for(final m in pattern.allMatches(rows)){
        stations.add(FrameRadioStation(index:int.parse(m.group(1)!),
          name:decoded(m.group(2)!),url:decoded(m.group(3)!),custom:m.group(4)=='1'));
      }
      stations.sort((a,b)=>a.index.compareTo(b.index));
      return FrameRadioSnapshot(selectedIndex:int.tryParse(values['radioIndex']??'')??0,
        catalog:catalog,stations:stations);
    }finally{adb.close();}
  }

  Future<void> saveFrameRadioCatalog(TvDevice device,Map<String,dynamic> catalog,int selectedIndex) async {
    final encoded=base64Url.encode(utf8.encode(jsonEncode(catalog))).replaceAll('=','');
    if(encoded.length>90000)throw ArgumentError('Radio catalog is too large');
    await _apply(device,'--es radioCatalog $encoded --ei radioIndex \${selectedIndex<0?0:selectedIndex}');
  }

  static bool validFrameRadioUrl(String value) {
    final text=value.trim();
    final uri=Uri.tryParse(text);
    return uri!=null&&(uri.scheme=='http'||uri.scheme=='https')&&uri.host.isNotEmpty
        &&text.length<=2048&&!text.contains(RegExp(r'\s'));
  }

'''
anchor="  Future<void> setFrameRadioVolume(TvDevice device, int volume) {"
s=manager.read_text(encoding="utf-8")
if api.strip() not in s:
    if s.count(anchor)!=1: raise SystemExit("Missing radio volume method anchor")
    s=s.replace(anchor,api+anchor,1)
if "class FrameRadioSnapshot" not in s:
    s=s.rstrip()+"""

class FrameRadioStation {
  final int index;
  final String name;
  final String url;
  final bool custom;
  const FrameRadioStation({required this.index,required this.name,required this.url,required this.custom});
}

class FrameRadioSnapshot {
  final int selectedIndex;
  final Map<String,dynamic> catalog;
  final List<FrameRadioStation> stations;
  const FrameRadioSnapshot({required this.selectedIndex,required this.catalog,required this.stations});
}
"""
manager.write_text(s,encoding="utf-8")

page=r'''import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/tv_device.dart';
import '../services/adb_package_manager.dart';
import '../theme/app_theme.dart';
import '../l10n/l10n.dart';

class FrameRadioStationsScreen extends ConsumerStatefulWidget {
  final TvDevice tv;
  const FrameRadioStationsScreen({super.key,required this.tv});
  @override
  ConsumerState<FrameRadioStationsScreen> createState()=>_FrameRadioStationsScreenState();
}

class _FrameRadioStationsScreenState extends ConsumerState<FrameRadioStationsScreen> {
  FrameRadioSnapshot? _snapshot;
  String? _error;
  String _query='';
  bool _busy=false;

  @override
  void initState(){super.initState();_load();}

  Future<void> _load() async {
    if(mounted)setState(()=>_busy=true);
    try{
      final result=await ref.read(adbServiceProvider).frameRadioSnapshot(widget.tv);
      if(mounted)setState(()=>_snapshot=result);
    }catch(e){if(mounted)setState(()=>_error=e.toString());}
    finally{if(mounted)setState(()=>_busy=false);}
  }

  List<dynamic> _array(String key){
    final value=_snapshot?.catalog[key];
    return value is List?List<dynamic>.from(value):<dynamic>[];
  }

  Map<String,dynamic> _catalog({List<dynamic>? custom,List<dynamic>? hidden})=>
      {'custom':custom??_array('custom'),'hidden':hidden??_array('hidden')};

  Future<void> _save(Map<String,dynamic> catalog,int index) async {
    setState(()=>_busy=true);
    try{
      await ref.read(adbServiceProvider).saveFrameRadioCatalog(widget.tv,catalog,index);
      await _load();
      if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Радиостанции сохранены'))));
    }catch(e){
      if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Не удалось сохранить список: {0}',[e.toString()]))));
      if(mounted)setState(()=>_busy=false);
    }
  }

  Future<void> _add() async {
    final name=TextEditingController(),url=TextEditingController();
    final accepted=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:Text(tr('Новая радиостанция')),
      content:Column(mainAxisSize:MainAxisSize.min,children:[
        TextField(controller:name,maxLength:80,decoration:InputDecoration(labelText:tr('Название'))),
        TextField(controller:url,keyboardType:TextInputType.url,
          decoration:InputDecoration(labelText:tr('Ссылка на поток HTTP/HTTPS'))),
      ]),
      actions:[
        TextButton(onPressed:()=>Navigator.pop(ctx,false),child:Text(tr('Отмена'))),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:Text(tr('Добавить'))),
      ],
    ));
    final n=name.text.trim(),u=url.text.trim();name.dispose();url.dispose();
    if(accepted!=true||!mounted)return;
    if(n.isEmpty||n.length>80||!AdbPackageManager.validFrameRadioUrl(u)){
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Проверьте название и ссылку HTTP/HTTPS на аудиопоток.'))));return;
    }
    final snap=_snapshot;if(snap==null)return;
    if(snap.stations.any((s)=>s.url==u)){
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Эта станция уже есть в списке.'))));return;
    }
    final custom=_array('custom')..add({'name':n,'url':u});
    final hidden=_array('hidden')..removeWhere((x)=>x==u);
    await _save(_catalog(custom:custom,hidden:hidden),snap.stations.length);
  }

  Future<void> _remove(FrameRadioStation station) async {
    final snap=_snapshot;if(snap==null)return;
    final custom=_array('custom'),hidden=_array('hidden');
    if(station.custom){custom.removeWhere((x)=>x is Map&&x['url']==station.url);}
    else if(!hidden.contains(station.url)){hidden.add(station.url);}
    final remaining=snap.stations.where((x)=>x.url!=station.url).toList();
    var next=0;
    if(remaining.isNotEmpty){
      if(snap.selectedIndex==station.index){
        next=station.index.clamp(0,remaining.length-1);
      }else{
        final selected=snap.stations.where((x)=>x.index==snap.selectedIndex);
        final selectedUrl=selected.isEmpty?null:selected.first.url;
        final found=remaining.indexWhere((x)=>x.url==selectedUrl);
        next=found>=0?found:0;
      }
    }
    await _save(_catalog(custom:custom,hidden:hidden),next);
  }

  Future<void> _select(FrameRadioStation station) async {
    final snap=_snapshot;
    if(snap==null||station.index==snap.selectedIndex)return;
    await _save(_catalog(),station.index);
  }

  @override
  Widget build(BuildContext context){
    final all=_snapshot?.stations??const <FrameRadioStation>[];
    final q=_query.trim().toLowerCase();
    final filtered=q.isEmpty?all:all.where((x)=>x.name.toLowerCase().contains(q)||x.url.toLowerCase().contains(q)).toList();
    return Scaffold(
      appBar:AppBar(title:Text(tr('Радиостанции')),actions:[
        IconButton(onPressed:_busy?null:_load,icon:const Icon(Icons.refresh)),
        IconButton(onPressed:_busy?null:_add,icon:const Icon(Icons.add)),
      ]),
      body:Column(children:[
        Padding(padding:const EdgeInsets.fromLTRB(16,8,16,8),child:TextField(
          onChanged:(v)=>setState(()=>_query=v),
          decoration:InputDecoration(prefixIcon:const Icon(Icons.search),hintText:tr('Поиск станции'),
            suffixIcon:_query.isEmpty?null:IconButton(onPressed:()=>setState(()=>_query=''),icon:const Icon(Icons.close))),
        )),
        if(_busy)const LinearProgressIndicator(),
        if(_error!=null)Padding(padding:const EdgeInsets.all(12),child:Text(_error!,style:TextStyle(color:AppColors.warn))),
        Expanded(child:filtered.isEmpty?Center(child:Text(tr('Станции не найдены'))):ListView.builder(
          itemCount:filtered.length,
          itemBuilder:(ctx,i){
            final station=filtered[i],selected=station.index==(_snapshot?.selectedIndex??-1);
            return ListTile(
              leading:Icon(selected?Icons.radio_button_checked:Icons.radio_button_unchecked,
                color:selected?AppColors.accent:AppColors.fgMuted),
              title:Text(station.name,maxLines:1,overflow:TextOverflow.ellipsis),
              subtitle:Text(station.custom?tr('Моя станция'):station.url,maxLines:1,overflow:TextOverflow.ellipsis),
              onTap:_busy?null:()=>_select(station),
              trailing:IconButton(tooltip:tr('Удалить из списка'),onPressed:_busy?null:()=>_remove(station),
                icon:const Icon(Icons.delete_outline)),
            );
          },
        )),
      ]),
      floatingActionButton:FloatingActionButton(onPressed:_busy?null:_add,child:const Icon(Icons.add)),
    );
  }
}
'''
if not screen.exists():screen.write_text(page,encoding="utf-8")
elif "class FrameRadioStationsScreen" not in screen.read_text(encoding="utf-8"):raise SystemExit("Unexpected station screen path exists")

s=test.read_text(encoding="utf-8")
if "validFrameRadioUrl" not in s:
    marker="void main() {"
    block="""void main() {
  test('radio station URLs accept only valid HTTP(S) hosts', () {
    expect(AdbPackageManager.validFrameRadioUrl('https://radio.example/live.mp3'), isTrue);
    expect(AdbPackageManager.validFrameRadioUrl('http://radio.example:8000/stream'), isTrue);
    expect(AdbPackageManager.validFrameRadioUrl('file:///sdcard/music.mp3'), isFalse);
    expect(AdbPackageManager.validFrameRadioUrl('javascript:alert(1)'), isFalse);
    expect(AdbPackageManager.validFrameRadioUrl('https:///missing-host'), isFalse);
  });
"""
    if s.count(marker)!=1:raise SystemExit("Test main marker changed")
    test.write_text(s.replace(marker,block,1),encoding="utf-8")
# Register UI strings in the same source table used by the app's localization generator.
keys_path=ROOT/"tools/l10n/keys.json"
keys=json.loads(keys_path.read_text(encoding="utf-8"))
langs=json.loads((ROOT/"tools/l10n/langs.json").read_text(encoding="utf-8"))
new_keys=[
 "Радиостанции","Поиск станции","Новая радиостанция","Название","Ссылка на поток HTTP/HTTPS",
 "Обновите лаунчер на телевизоре до версии 2.91, чтобы управлять списком станций.",
 "Моя станция","Удалить из списка","Радиостанции сохранены",
 "Не удалось сохранить список: {0}",
 "Проверьте название и ссылку HTTP/HTTPS на аудиопоток.",
 "Эта станция уже есть в списке.","Станции не найдены"
]
added=[x for x in new_keys if x not in keys]
if added:
 expected=len(keys)
 english={
  "Радиостанции":"Radio stations","Поиск станции":"Search stations","Новая радиостанция":"New radio station",
  "Обновите лаунчер на телевизоре до версии 2.91, чтобы управлять списком станций.":"Update the TV launcher to version 2.91 to manage stations.",
  "Название":"Name","Ссылка на поток HTTP/HTTPS":"HTTP/HTTPS stream URL","Моя станция":"My station",
  "Удалить из списка":"Remove from list","Радиостанции сохранены":"Radio stations saved",
  "Не удалось сохранить список: {0}":"Could not save list: {0}",
  "Проверьте название и ссылку HTTP/HTTPS на аудиопоток.":"Check the name and HTTP/HTTPS audio stream URL.",
  "Эта станция уже есть в списке.":"This station is already in the list.","Станции не найдены":"No stations found"
 }
 for lang in langs:
  p=ROOT/f"tools/l10n/tr_{lang}.json"; vals=json.loads(p.read_text(encoding="utf-8"))
  if len(vals)!=expected: raise SystemExit(f"{p.name}: expected {expected} translations, found {len(vals)}")
  vals.extend([english[x] if lang=="en" else "" for x in added])
  p.write_text(json.dumps(vals,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 keys.extend(added);keys_path.write_text(json.dumps(keys,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
import subprocess
subprocess.run([sys.executable,str(ROOT/"tools/l10n/gen.py")],cwd=ROOT,check=True)
print("Phone: station search, selection, custom add and delete/hide flows are installed.")
