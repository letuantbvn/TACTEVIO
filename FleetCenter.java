package vn.streamdesk.remote;

import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.*;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

final class FleetCenter {
    final MainActivity a;
    final Handler ui=new Handler(Looper.getMainLooper());
    final ScheduledExecutorService pool=Executors.newScheduledThreadPool(4);
    final ArrayList<Row> rows=new ArrayList<>();
    final ArrayDeque<JSONObject> timeline=new ArrayDeque<>();
    final String[] metrics={"cpu","ram","gpu","disk","rx_mbps","tx_mbps","rtt_ms"};
    final String[] rules={"cpu","ram","gpu","disk","rtt_ms"};
    final double[] thresholds={90,90,95,90,250};
    boolean alerts=false,offlineAlert=true;
    volatile boolean closed=false;
    AlertDialog dialog;
    TextView overview,health,events,alertCount;
    Spinner metric;
    Graph chart;
    List<DiscoveryManager.Endpoint> discovered=Collections.emptyList();
    long discoveryAt=-20000;
    static final class Row {
        final JSONObject record; final TextView view; final String id;
        final ArrayDeque<JSONObject> history=new ArrayDeque<>();
        final ArrayDeque<Long> rtts=new ArrayDeque<>();
        final Map<String,Integer> streak=new HashMap<>();
        final Set<String> active=new HashSet<>();
        String state="Checking"; JSONObject data=null; long last=0,rtt=0,requestRtt=0; int reconnects=0; boolean selected=false;
        Row(JSONObject r,TextView v,String id){record=r;view=v;this.id=id;}
    }
    FleetCenter(MainActivity activity){a=activity;SharedPreferences p=a.getPreferences(0);alerts=p.getBoolean("fleet_alert_enabled",false);offlineAlert=p.getBoolean("fleet_alert_offline",true);for(int i=0;i<rules.length;i++)thresholds[i]=p.getInt("fleet_alert_"+rules[i],(int)thresholds[i]);}
    void show()throws Exception {
        JSONArray saved=a.vault.read();ArrayList<JSONObject> records=new ArrayList<>();
        for(int i=0;i<saved.length();i++)records.add(saved.getJSONObject(i));
        Collections.sort(records,(x,y)->Boolean.compare(y.optBoolean("favorite"),x.optBoolean("favorite")));
        LinearLayout l=a.vertical();l.setPadding(a.dp(16),a.dp(8),a.dp(16),a.dp(12));
        overview=a.text("",15,a.ACCENT);l.addView(overview);
        l.addView(a.text("Read-only fleet / 4 workers / tap up to 4 PCs to compare",11,a.MUTED));
        for(int i=0;i<Math.min(12,records.size());i++){
            JSONObject rec=records.get(i);
            TextView t=a.text(rec.optString("name","PC")+" / Checking",13,a.INK);
            t.setPadding(a.dp(12),a.dp(12),a.dp(12),a.dp(12));t.setBackground(a.outline(a.PANEL,a.EDGE,9));
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.topMargin=a.dp(8);l.addView(t,p);
            Row row=new Row(rec,t,"PC-"+(i+1));row.selected=i<4;rows.add(row);
            t.setOnClickListener(v->{int count=0;for(Row r:rows)if(r.selected)count++;if(row.selected||count<4)row.selected=!row.selected;else Toast.makeText(a,"Select at most four PCs",Toast.LENGTH_SHORT).show();});
        }
        if(records.size()>12)l.addView(a.text("First 12 saved PCs (favorites first).",11,a.MUTED));
        if(rows.isEmpty())l.addView(a.text("Pair a PC first in Devices.",13,a.INK));
        metric=new Spinner(a);ArrayAdapter<String> adapter=new ArrayAdapter<>(a,android.R.layout.simple_spinner_dropdown_item,metrics);metric.setAdapter(adapter);l.addView(metric);
        chart=new Graph();l.addView(chart,new LinearLayout.LayoutParams(-1,a.dp(200)));
        l.addView(a.text("Connection health / HTTPS RTT, successive RTT difference",12,a.ACCENT));health=a.text("",11,a.INK);l.addView(health);
        Button settings=new Button(a);settings.setText("Alert thresholds");settings.setOnClickListener(v->configure());l.addView(settings);
        alertCount=a.text("",12,a.ACCENT);l.addView(alertCount);
        events=a.text("",11,a.INK);l.addView(events);
        Button export=new Button(a);export.setText("Share redacted diagnostics");export.setOnClickListener(v->export());l.addView(export);
        ScrollView s=new ScrollView(a);s.addView(l);
        dialog=new AlertDialog.Builder(a).setTitle("Multi-PC Operations Center 3.1.0").setView(s).setPositiveButton("Close",null).create();
        dialog.setOnDismissListener(d->close());dialog.show();
        for(Row row:rows)pool.scheduleWithFixedDelay(()->poll(row),0,3,TimeUnit.SECONDS);
        ui.post(refresh);
    }
    synchronized List<DiscoveryManager.Endpoint> scan(){
        long now=SystemClock.elapsedRealtime();if(now-discoveryAt>12000){discovered=DiscoveryManager.scan(a);discoveryAt=SystemClock.elapsedRealtime();}return new ArrayList<>(discovered);
    }
    JSONObject request(Row row)throws Exception{
        JSONObject rec=row.record;String host=rec.getString("host");if(!a.validIP(host))throw new SecurityException();
        Net n=a.fromRecord(rec);
        try{long start=SystemClock.elapsedRealtime();JSONObject result=verify(n.postFleet(),rec);row.requestRtt=SystemClock.elapsedRealtime()-start;return result;}
        catch(Net.HttpFailure|SecurityException e){throw e;}
        catch(Exception original){
            if(trust(original)||closed)throw original;
            String expected=rec.optString("server_id","");if(expected.isEmpty())throw original;
            int tried=0;
            for(DiscoveryManager.Endpoint ep:scan()){
                if(closed)throw original;
                if(!expected.equals(ep.id)||!a.validIP(ep.host)||(ep.host.equals(n.host)&&ep.port==n.port))continue;
                if(++tried>2)break;
                try{
                    Net candidate=new Net(ep.host,ep.port,n.pin,n.token);
                    long start=SystemClock.elapsedRealtime();JSONObject result=verify(candidate.postFleet(),rec);row.requestRtt=SystemClock.elapsedRealtime()-start;
                    if(closed)throw original;
                    if(!a.vault.updateFleetEndpoint(n.pin,n.token,expected,ep.host,ep.port))throw new SecurityException();
                    rec.put("host",ep.host);rec.put("port",ep.port);return result;
                }catch(Exception ignored){}
            }
            throw original;
        }
    }
    boolean trust(Throwable e){for(Throwable x=e;x!=null;x=x.getCause())if(x instanceof java.security.cert.CertificateException||x instanceof javax.net.ssl.SSLHandshakeException)return true;return false;}
    JSONObject verify(JSONObject result,JSONObject rec)throws Exception{
        String id=UUID.fromString(result.getString("server_id")).toString();String expected=rec.optString("server_id","");
        if(!expected.isEmpty()&&!id.equals(expected))throw new SecurityException();return result;
    }
    void poll(Row row){
        if(closed)return;String state="Offline";JSONObject data=null;long rtt=-1;
        try{
            JSONObject result=request(row);rtt=row.requestRtt;
            data=result.getJSONObject("monitor");String sample=data.optString("status","unknown");long age=result.optLong("sample_age_ms",-1);state="Online";
            if(!sample.equals("ready")){state="Online / warming or degraded";data=null;}else if(age<0||age>5000){state="Online / stale data";data=null;}
        }catch(Net.HttpFailure e){state=e.status==401?"Revoked":e.status==403?"Denied":e.status==404?"Upgrade PC":e.status==429?"Rate limited":"Unavailable";}
        catch(SecurityException e){state="Trust error";}
        catch(Exception e){if(trust(e))state="Trust error";}
        final String st=state;final JSONObject m=data;final long rt=rtt;
        ui.post(()->{if(!closed)record(row,st,m,rt);});
    }
    void event(Row r,String kind,String detail){
        try{JSONObject o=new JSONObject();o.put("device",r.id);o.put("kind",kind);o.put("detail",detail);o.put("at",System.currentTimeMillis()/1000);timeline.add(o);while(timeline.size()>300)timeline.removeFirst();}catch(Exception ignored){}
    }
    double value(JSONObject m,String k){if(m==null)return Double.NaN;double v=m.optDouble(k,Double.NaN);return Double.isNaN(v)||Double.isInfinite(v)||v<0||v>1e18||((k.equals("cpu")||k.equals("ram")||k.equals("gpu")||k.equals("disk"))&&v>100)?Double.NaN:v;}
    void evaluate(Row r,String k,boolean high,boolean clear){
        if(!alerts)return;
        if(high){int n=Math.min(2,r.streak.containsKey(k)?r.streak.get(k)+1:1);r.streak.put(k,n);if(n>=2&&r.active.add(k))event(r,"alert",k);}
        else{r.streak.put(k,0);if(clear&&r.active.remove(k))event(r,"recovered",k);}
    }
    void record(Row r,String state,JSONObject data,long rtt){
        if(!state.equals(r.state)){event(r,"connection",state);if(!r.state.startsWith("Online")&&!r.state.equals("Checking")&&state.startsWith("Online")){r.reconnects++;event(r,"reconnect","Online");}}
        r.state=state;r.data=data;r.last=SystemClock.elapsedRealtime();r.rtt=rtt;
        JSONObject point=new JSONObject();
        try{
            point.put("at",System.currentTimeMillis()/1000.0);
            for(String k:metrics){double v=k.equals("rtt_ms")?(rtt>=0?rtt:Double.NaN):k.equals("rx_mbps")?value(data,"network_rx_bps")*8/1e6:k.equals("tx_mbps")?value(data,"network_tx_bps")*8/1e6:value(data,k);point.put(k,Double.isNaN(v)?JSONObject.NULL:v);}
            r.history.add(point);while(r.history.size()>180)r.history.removeFirst();
            if(rtt>=0){r.rtts.add(rtt);while(r.rtts.size()>60)r.rtts.removeFirst();}
            for(int i=0;i<rules.length;i++){double v=point.optDouble(rules[i],Double.NaN);evaluate(r,rules[i],v>=thresholds[i],v<thresholds[i]*(i==4?.90:.95));}
            if(offlineAlert)evaluate(r,"connection",!state.startsWith("Online"),state.startsWith("Online"));
        }catch(Exception ignored){}
    }
    String stats(Row r){double sum=0,diff=0;Long previous=null;for(long v:r.rtts){sum+=v;if(previous!=null)diff+=Math.abs(v-previous);previous=v;}int n=r.rtts.size();return "RTT avg "+(n==0?"—":String.format(Locale.US,"%.1f",sum/n))+" ms / jitter "+(n<2?"—":String.format(Locale.US,"%.1f",diff/(n-1)))+" ms / reconnects "+r.reconnects;}
    String pct(JSONObject m,String k){double n=value(m,k);return Double.isNaN(n)?"—":String.format(Locale.US,"%.1f%%",n);}
    String rate(JSONObject m,String k){double n=value(m,k);return Double.isNaN(n)?"—":String.format(Locale.US,"%.2f",n*8/1000000);}
    final Runnable refresh=new Runnable(){public void run(){
        if(closed)return;int count=0,active=0;long now=SystemClock.elapsedRealtime();StringBuilder h=new StringBuilder(),e=new StringBuilder();
        for(Row r:rows){
            String state=r.state;JSONObject m=r.data;if(state.startsWith("Online")&&now-r.last>15000){state="Stale";m=null;}
            String title=(r.selected?"[Compare] ":"")+r.record.optString("name","PC")+" / "+state;
            if(state.startsWith("Online"))count++;if(r.last>0)title+=" / "+((now-r.last)/1000)+"s ago";
            if(state.equals("Online")&&m!=null)title+="\nCPU "+pct(m,"cpu")+"  RAM "+pct(m,"ram")+"  GPU "+pct(m,"gpu")+"  Disk "+pct(m,"disk")+"\nRX "+rate(m,"network_rx_bps")+" Mbps  TX "+rate(m,"network_tx_bps")+" Mbps  HTTPS RTT "+r.rtt+" ms";
            r.view.setText(title);r.view.setBackground(a.outline(a.PANEL,r.selected?a.ACCENT:a.EDGE,9));active+=r.active.size();
            h.append(r.id).append(" / ").append(r.record.optString("name","PC")).append(" / ").append(stats(r)).append('\n');
        }
        Iterator<JSONObject> it=timeline.descendingIterator();for(int i=0;i<12&&it.hasNext();i++){JSONObject t=it.next();e.append(t.optString("device")).append(" / ").append(t.optString("kind")).append(" / ").append(t.optString("detail")).append('\n');}
        overview.setText(count+" / "+rows.size()+" PCs online");health.setText(h.toString());alertCount.setText(alerts?active+" active alerts / foreground only":"Alerts disabled");events.setText(e.toString());chart.invalidate();ui.postDelayed(this,500);
    }};
    void configure(){
        LinearLayout l=a.vertical();CheckBox enabled=new CheckBox(a);enabled.setText("Enable foreground alerts");enabled.setChecked(alerts);l.addView(enabled);
        CheckBox offline=new CheckBox(a);offline.setText("Connection failures");offline.setChecked(offlineAlert);l.addView(offline);
        EditText[] fields=new EditText[rules.length];for(int i=0;i<rules.length;i++){l.addView(a.text(rules[i],12,a.INK));fields[i]=new EditText(a);fields[i].setInputType(2);fields[i].setText(""+(int)thresholds[i]);l.addView(fields[i]);}
        ScrollView scroll=new ScrollView(a);scroll.addView(l);
        new AlertDialog.Builder(a).setTitle("Fleet alert thresholds").setView(scroll).setNegativeButton("Cancel",null).setPositiveButton("Save",(d,w)->{
            try{int[] next=new int[rules.length];for(int i=0;i<rules.length;i++){next[i]=Integer.parseInt(fields[i].getText().toString());if(next[i]<1||next[i]>(i==4?5000:100))throw new IllegalArgumentException();}
                alerts=enabled.isChecked();offlineAlert=offline.isChecked();SharedPreferences.Editor p=a.getPreferences(0).edit().putBoolean("fleet_alert_enabled",alerts).putBoolean("fleet_alert_offline",offlineAlert);
                for(int i=0;i<rules.length;i++){thresholds[i]=next[i];p.putInt("fleet_alert_"+rules[i],next[i]);}p.apply();for(Row r:rows){r.streak.clear();r.active.clear();}
            }catch(Exception ex){Toast.makeText(a,"Invalid threshold",Toast.LENGTH_SHORT).show();}
        }).show();
    }
    void export(){
        try{JSONObject report=new JSONObject();report.put("schema",1);report.put("scope","current session");JSONArray devices=new JSONArray(),ev=new JSONArray();
            for(Row r:rows){JSONObject o=new JSONObject();o.put("device",r.id);o.put("reconnects",r.reconnects);JSONArray samples=new JSONArray();for(JSONObject point:r.history)samples.put(point);o.put("samples",samples);devices.put(o);}
            for(JSONObject t:timeline)ev.put(t);report.put("devices",devices);report.put("events",ev);JSONObject settings=new JSONObject();settings.put("enabled",alerts);settings.put("offline",offlineAlert);for(int i=0;i<rules.length;i++)settings.put(rules[i],thresholds[i]);report.put("thresholds",settings);
            Intent intent=new Intent(Intent.ACTION_SEND);intent.setType("text/plain");intent.putExtra(Intent.EXTRA_TEXT,report.toString());a.startActivity(Intent.createChooser(intent,"Share anonymized fleet diagnostics"));
        }catch(Exception e){Toast.makeText(a,"Export failed",Toast.LENGTH_SHORT).show();}
    }
    final class Graph extends View{
        final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);final int[] colors={0xff77cba0,0xff68bbda,0xfff1a85d,0xffa394eb};
        Graph(){super(a);}
        protected void onDraw(Canvas c){super.onDraw(c);c.drawColor(a.PANEL);String key=String.valueOf(metric.getSelectedItem());float left=a.dp(35),top=a.dp(28),right=getWidth()-a.dp(8),bottom=getHeight()-a.dp(18);if(right<=left||bottom<=top)return;
            double max=key.equals("cpu")||key.equals("ram")||key.equals("gpu")||key.equals("disk")?100:1;
            if(max==1)for(Row r:rows)if(r.selected)for(JSONObject v:r.history){double n=v.optDouble(key,Double.NaN);if(!Double.isNaN(n))max=Math.max(max,n*1.15);}
            double end=System.currentTimeMillis()/1000.0,start=end-300;
            for(int i=0;i<5;i++){float y=top+(bottom-top)*i/4;p.setColor(a.EDGE);p.setStrokeWidth(a.dp(1));c.drawLine(left,y,right,y,p);p.setColor(a.MUTED);p.setTextSize(a.dp(9));c.drawText(String.format(Locale.US,"%.0f",max*(4-i)/4),2,y+3,p);}
            int index=0;for(Row r:rows)if(r.selected&&index<4){p.setColor(colors[index]);p.setTextSize(a.dp(10));c.drawText(r.id,left+index*(right-left)/4,a.dp(13),p);float px=0,py=0;double prev=-100;for(JSONObject v:r.history){double n=v.optDouble(key,Double.NaN),t=v.optDouble("at",0);if(Double.isNaN(n)||t<start||t>end){prev=-100;continue;}float x=left+(right-left)*(float)((t-start)/300),y=bottom-(bottom-top)*(float)(Math.min(n,max)/max);p.setStrokeWidth(a.dp(2));if(t-prev<=15)c.drawLine(px,py,x,y,p);c.drawCircle(x,y,a.dp(2),p);px=x;py=y;prev=t;}index++;}
            p.setColor(a.MUTED);c.drawText("-5 min",left,getHeight()-3,p);c.drawText("Now",right-a.dp(24),getHeight()-3,p);
        }
    }
    void close(){if(closed)return;closed=true;pool.shutdownNow();ui.removeCallbacksAndMessages(null);if(dialog!=null&&dialog.isShowing())dialog.dismiss();}
}
