#!/usr/bin/env python3
"""TV-side custom radio catalog and active-station switching."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT=Path(sys.argv[1]).resolve()
L=ROOT/"launcher/src/com/p8495pstar/tvassistant/launcher"
def once(p, old, new, label):
    s=p.read_text(encoding="utf-8")
    if new in s and old not in s: return
    if s.count(old)!=1: raise SystemExit(f"{label}: anchor count {s.count(old)}")
    p.write_text(s.replace(old,new,1),encoding="utf-8")
def method(p,start,end,new,label):
    s=p.read_text(encoding="utf-8")
    if new.strip() in s: return
    if s.count(start)!=1 or s.count(end)!=1: raise SystemExit(f"{label}: method anchors changed")
    a=s.index(start); b=s.index(end,a+len(start))
    p.write_text(s[:a]+new.rstrip()+"\n\n"+s[b:],encoding="utf-8")

catalog=L/"RadioCatalog.java"
java=r'''package com.p8495pstar.tvassistant.launcher;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.util.Base64;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

final class RadioCatalog {
    private static final String KEY="radioCatalog";
    static final class Item {
        final String name,url; final boolean custom;
        Item(String n,String u,boolean c){name=n;url=u;custom=c;}
    }
    private static SharedPreferences prefs(Context c){return c.getSharedPreferences(Prefs.FILE,Context.MODE_PRIVATE);}
    static String encoded(Context c){
        String s=prefs(c).getString(KEY,"{\"custom\":[],\"hidden\":[]}");
        return Base64.encodeToString(s.getBytes(StandardCharsets.UTF_8),Base64.URL_SAFE|Base64.NO_WRAP|Base64.NO_PADDING);
    }
    static boolean validUrl(String s){
        if(s==null||s.length()>2048||s.contains(" "))return false;
        Uri u=Uri.parse(s); String scheme=u.getScheme();
        return u.getHost()!=null&&("http".equalsIgnoreCase(scheme)||"https".equalsIgnoreCase(scheme));
    }
    static void saveEncoded(Context c,String b64)throws JSONException{
        if(b64==null||b64.length()>90000)throw new JSONException("Invalid catalog size");
        JSONObject in=new JSONObject(new String(Base64.decode(b64,Base64.URL_SAFE|Base64.NO_WRAP|Base64.NO_PADDING),StandardCharsets.UTF_8));
        JSONArray customIn=in.optJSONArray("custom"), hiddenIn=in.optJSONArray("hidden");
        JSONArray customOut=new JSONArray(), hiddenOut=new JSONArray(); Set<String> seen=new HashSet<>();
        if(customIn!=null)for(int i=0;i<customIn.length()&&customOut.length()<100;i++){
            JSONObject x=customIn.optJSONObject(i); if(x==null)continue;
            String n=x.optString("name","").trim(),u=x.optString("url","").trim();
            if(n.isEmpty()||n.length()>80||!validUrl(u)||!seen.add(u))continue;
            JSONObject y=new JSONObject(); y.put("name",n); y.put("url",u); customOut.put(y);
        }
        if(hiddenIn!=null)for(int i=0;i<hiddenIn.length()&&hiddenOut.length()<500;i++){
            String u=hiddenIn.optString(i,"").trim(); if(validUrl(u)&&seen.add(u))hiddenOut.put(u);
        }
        JSONObject out=new JSONObject(); out.put("custom",customOut); out.put("hidden",hiddenOut);
        prefs(c).edit().putString(KEY,out.toString()).apply();
    }
    static List<Item> load(Context c){
        ArrayList<Item> out=new ArrayList<>(); Set<String> seen=new HashSet<>(),hidden=new HashSet<>();
        JSONObject cfg;
        try{
            cfg=new JSONObject(prefs(c).getString(KEY,"{\"custom\":[],\"hidden\":[]}"));
            JSONArray h=cfg.optJSONArray("hidden"); if(h!=null)for(int i=0;i<h.length();i++)hidden.add(h.optString(i));
        }catch(Exception e){cfg=new JSONObject();}
        int id=c.getResources().getIdentifier("radio_top_40","raw",c.getPackageName());
        if(id!=0){
            String name="Радио";
            try(InputStream raw=c.getResources().openRawResource(id);
                BufferedReader br=new BufferedReader(new InputStreamReader(raw,StandardCharsets.UTF_8))){
                String line;
                while((line=br.readLine())!=null){
                    line=line.trim();
                    if(line.startsWith("#EXTINF")){int comma=line.indexOf(',');name=comma<0?"Радио":line.substring(comma+1).trim();}
                    else if(validUrl(line)){if(!hidden.contains(line)&&seen.add(line))out.add(new Item(name.isEmpty()?"Радио":name,line,false));name="Радио";}
                }
            }catch(Exception ignored){}
        }
        JSONArray custom=cfg.optJSONArray("custom");
        if(custom!=null)for(int i=0;i<custom.length();i++){
            JSONObject x=custom.optJSONObject(i); if(x==null)continue;
            String n=x.optString("name","Радио").trim(),u=x.optString("url","").trim();
            if(validUrl(u)&&!hidden.contains(u)&&seen.add(u))out.add(new Item(n.isEmpty()?"Радио":n,u,true));
        }
        return out;
    }
}
'''
if not catalog.exists(): catalog.write_text(java,encoding="utf-8")
elif "class RadioCatalog" not in catalog.read_text(encoding="utf-8"): raise SystemExit("Unexpected RadioCatalog.java")

radio=L/"FrameRadio.java"
method(radio,"    private List<Station> readStations() {\n",
       "    /** PLS and link-list M3U are expanded; HLS .m3u8 remains a stream URL for MediaPlayer. */",
       """    private List<Station> readStations() {
        List<Station> out=new ArrayList<>();
        for(RadioCatalog.Item item:RadioCatalog.load(context))out.add(new Station(item.name,item.url));
        return out;
    }""","Use managed catalog")
once(radio,"    void start() {\n",'''    static void applyActiveStationIndex(int selected) {
        FrameRadio current=active;
        if(current==null)return;
        current.main.post(()->{
            List<Station> updated=current.readStations();
            if(updated==null||updated.isEmpty())return;
            current.stations=updated;
            current.index=Math.floorMod(selected,updated.size());
            current.prefs.setRadioIndex(current.index);
            current.failures=0;
            if(current.started)current.playCurrent();
        });
    }
    void start() {
''',"Apply selected station live")

state=L/"StateProvider.java"
once(state,'            c.addRow(new Object[]{"radioVolume", p.radioVolume()});\n',
     '            c.addRow(new Object[]{"radioVolume", p.radioVolume()});\n            c.addRow(new Object[]{"radioCatalog", RadioCatalog.encoded(getContext())});\n            c.addRow(new Object[]{"radioIndex", p.radioIndex()});\n',
     "Expose editable catalog")
once(state,'        if ("photos".equals(path)) {\n','''        if ("radioStations".equals(path)) {
            MatrixCursor c=new MatrixCursor(new String[]{"index","name","url","custom"});
            List<RadioCatalog.Item> items=RadioCatalog.load(getContext());
            for(int i=0;i<items.size();i++){RadioCatalog.Item x=items.get(i);
                c.addRow(new Object[]{i,Uri.encode(x.name),Uri.encode(x.url),x.custom?1:0});}
            return c;
        }
        if ("photos".equals(path)) {
''',"Add station query endpoint")

receiver=L/"ConfigReceiver.java"
once(receiver,'        if (intent.hasExtra("radioVolume")) {\n            p.setRadioVolume(intent.getIntExtra("radioVolume", 100));\n            FrameRadio.applyActiveVolume(p.radioVolume());\n        }\n',
'''        if (intent.hasExtra("radioVolume")) {
            p.setRadioVolume(intent.getIntExtra("radioVolume", 100));
            FrameRadio.applyActiveVolume(p.radioVolume());
        }
        if (intent.hasExtra("radioCatalog")) {
            try { RadioCatalog.saveEncoded(context,intent.getStringExtra("radioCatalog")); }
            catch(Exception e){HomeKeyService.log("radio catalog rejected: "+e);setResultCode(2);return;}
        }
        if (intent.hasExtra("radioIndex")) {
            p.setRadioIndex(intent.getIntExtra("radioIndex",0));
            FrameRadio.applyActiveStationIndex(p.radioIndex());
        }
''',"Accept station-list updates")

manifest=ROOT/"launcher/AndroidManifest.xml"
once(manifest,'android:versionCode="290"','android:versionCode="291"',"Launcher code 291")
once(manifest,'android:versionName="2.90"','android:versionName="2.91"',"Launcher version 2.91")
manager=ROOT/"lib/services/adb_package_manager.dart"
once(manager,"  static const bundledLauncherVersion = 290;\n","  static const bundledLauncherVersion = 291;\n  static const radioStationsLauncherVersion = 291;\n","Require launcher 2.91")
checks=[
"RadioCatalog.load(context)" in radio.read_text(encoding="utf-8"),
"applyActiveStationIndex" in radio.read_text(encoding="utf-8"),
'"radioStations".equals(path)' in state.read_text(encoding="utf-8"),
"RadioCatalog.encoded(getContext())" in state.read_text(encoding="utf-8"),
"RadioCatalog.saveEncoded(context" in receiver.read_text(encoding="utf-8"),
'android:versionName="2.91"' in manifest.read_text(encoding="utf-8"),
"bundledLauncherVersion = 291" in manager.read_text(encoding="utf-8"),\n"radio management min version": "radioStationsLauncherVersion = 291" in manager.read_text(encoding="utf-8"),\n"radio remains compatible with 2.90": "frameRadioLauncherVersion = 290" in manager.read_text(encoding="utf-8")]
if not all(checks): raise SystemExit("TV station catalog wiring validation failed")
print("TV: built-in and custom stations, hide list, provider and immediate station selection are wired.")
