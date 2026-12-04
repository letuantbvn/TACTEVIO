package vn.streamdesk.remote;
import android.app.*;
import android.os.*;
import android.content.*;
import android.text.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;
import java.util.concurrent.*;

final class Productivity {
    final MainActivity a;final SharedPreferences prefs;final ProductivityTimer timer=new ProductivityTimer();
    final ExecutorService io=Executors.newSingleThreadExecutor();AlertDialog dialog;boolean busy=false;boolean closed=false;
    TextView timerText,timerButton;
    Productivity(MainActivity a){this.a=a;prefs=a.getSharedPreferences("daily_productivity",0);
        long now=SystemClock.elapsedRealtime();timer.preset(prefs.getLong("duration",1500000),prefs.getBoolean("watch",false),now);
        timer.base=Math.max(0,Math.min(ProductivityTimer.MAX,prefs.getLong("base",timer.base)));timer.running=prefs.getBoolean("running",false);
        if(timer.running){long saved=prefs.getLong("elapsed",now),wall=prefs.getLong("wall",System.currentTimeMillis());long age=now-saved;
            if(age<0||Math.abs(age-(System.currentTimeMillis()-wall))>300000)age=Math.max(0,Math.min(ProductivityTimer.MAX,System.currentTimeMillis()-wall));
            timer.anchor=now-age;}else timer.anchor=now;
    }
    void persist(){long now=SystemClock.elapsedRealtime();prefs.edit().putLong("duration",timer.duration).putBoolean("watch",timer.stopwatch).putLong("base",timer.value(now)).putBoolean("running",timer.running).putLong("elapsed",now).putLong("wall",System.currentTimeMillis()).apply();}
    final Runnable tick=new Runnable(){public void run(){if(closed||a.suspended)return;
        if(timer.tick(SystemClock.elapsedRealtime())){persist();Toast.makeText(a,"Timer complete",Toast.LENGTH_LONG).show();}
        refreshTimer();a.ui.postDelayed(this,500);}};
    void start(){a.ui.removeCallbacks(tick);a.ui.postDelayed(tick,100);}
    void stop(){a.ui.removeCallbacks(tick);persist();if(dialog!=null)dialog.dismiss();}
    void close(){closed=true;stop();io.shutdownNow();}
    String clock(){long ms=timer.value(SystemClock.elapsedRealtime());return ProductivityTimer.format(timer.stopwatch?ms/1000*1000:ms);}
    String timerStatus(){return (timer.stopwatch?"Stopwatch":"Countdown")+" / "+(timer.running?"Running":"Paused");}
    String note(){return prefs.getString("note","");}
    JSONArray tasks(){try{return new JSONArray(prefs.getString("tasks","[]"));}catch(Exception e){return new JSONArray();}}
    void tasks(JSONArray rows){prefs.edit().putString("tasks",rows.toString()).apply();}
    String count(){JSONArray rows=tasks();int done=0;for(int i=0;i<rows.length();i++){JSONObject q=rows.optJSONObject(i);if(q!=null&&q.optBoolean("done"))done++;}return done+" / "+rows.length();}
    LinearLayout panel(){LinearLayout p=a.vertical();p.setPadding(a.dp(16),a.dp(8),a.dp(16),a.dp(8));return p;}
    TextView button(LinearLayout p,String title,Runnable fn){TextView b=a.pill(title,fn);p.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;}
    AlertDialog show(String title,LinearLayout p){if(dialog!=null)dialog.dismiss();ScrollView s=new ScrollView(a);s.addView(p);AlertDialog d=new AlertDialog.Builder(a).setTitle(title).setView(s).setNegativeButton("Close",null).create();dialog=d;d.setOnDismissListener(x->{if(dialog==d){dialog=null;timerText=null;timerButton=null;}});d.show();return d;}
    void menu(){LinearLayout p=panel();button(p,"Focus Timer / Stopwatch",()->openTimer(false));button(p,"Checklist",()->openTasks());button(p,"Quick Note",()->openNote());button(p,"Quick Share",()->openShare());button(p,"Smart App Dock",()->openDock());show("Daily Productivity",p);}
    void refreshTimer(){if(timerText!=null)timerText.setText(clock());if(timerButton!=null)timerButton.setText(timer.running?"Pause":"Start / Resume");}
    void openTimer(boolean watch){LinearLayout p=panel();show("Focus Timer / Stopwatch",p);
        timerText=a.text(clock(),36,a.INK);timerText.setGravity(Gravity.CENTER);p.addView(timerText);
        LinearLayout presets=a.horizontal();p.addView(presets);
        for(int minutes:new int[]{25,5,15}){TextView b=a.pill(minutes+" min",()->{timer.preset(minutes*60000L,false,SystemClock.elapsedRealtime());persist();refreshTimer();});presets.addView(b,new LinearLayout.LayoutParams(0,-2,1));}
        EditText custom=new EditText(a);custom.setHint("Custom minutes (1–1440)");custom.setInputType(2);p.addView(custom);button(p,"Set custom countdown",()->{try{int n=Integer.parseInt(custom.getText().toString());if(n<1||n>1440)throw new Exception();timer.preset(n*60000L,false,SystemClock.elapsedRealtime());persist();refreshTimer();}catch(Exception e){custom.setError("1–1440 minutes");}});
        button(p,"Stopwatch mode",()->{timer.preset(1500000,true,SystemClock.elapsedRealtime());persist();refreshTimer();});
        timerButton=button(p,timer.running?"Pause":"Start / Resume",()->{timer.toggle(SystemClock.elapsedRealtime());persist();refreshTimer();});button(p,"Reset",()->{timer.reset(SystemClock.elapsedRealtime());persist();refreshTimer();});
        p.addView(a.text("25 min focus / 5 min break presets. Timer completes in the foreground; no background alarm.",12,a.MUTED));
    }
    void openNote(){LinearLayout p=panel();EditText e=new EditText(a);e.setGravity(Gravity.TOP);e.setMinLines(5);e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4000)});e.setText(note());p.addView(e);button(p,"Save note on this phone",()->{prefs.edit().putString("note",e.getText().toString()).apply();if(dialog!=null)dialog.dismiss();});show("Quick Note • local only",p);}
    void openTasks(){LinearLayout p=panel();LinearLayout rows=a.vertical();p.addView(rows);EditText input=new EditText(a);input.setSingleLine(true);input.setHint("New task");input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(160)});p.addView(input);
        Runnable render=()->renderTasks(rows);button(p,"Add task",()->{String t=input.getText().toString().trim();JSONArray q=tasks();if(t.isEmpty()||q.length()>=40){input.setError("Enter a task; maximum 40");return;}q.put(a.obj("text",t,"done",false));tasks(q);input.setText("");render.run();});render.run();show("Checklist • local only",p);}
    void renderTasks(LinearLayout rows){rows.removeAllViews();JSONArray list=tasks();for(int i=0;i<list.length();i++){final int at=i;JSONObject q=list.optJSONObject(i);if(q==null)continue;LinearLayout row=a.horizontal();CheckBox b=new CheckBox(a);b.setText(q.optString("text"));b.setChecked(q.optBoolean("done"));row.addView(b,new LinearLayout.LayoutParams(0,-2,1));b.setOnCheckedChangeListener((v,on)->{JSONArray next=tasks();JSONObject task=next.optJSONObject(at);if(task!=null){try{task.put("done",on);tasks(next);}catch(Exception ignored){}}});TextView del=a.pill("Remove",()->{JSONArray next=tasks();next.remove(at);tasks(next);renderTasks(rows);});row.addView(del);rows.addView(row);}}
    interface Result{void done(JSONObject r);}
    void request(String route,JSONObject data,boolean mutation,Result cb,TextView status){
        if(busy){status.setText("Request in progress");return;}
        Net n=a.net;long g=a.gen,epoch=a.commandEpoch;String sid=a.sessionId;AlertDialog target=dialog;
        if(!a.ready||n==null||sid.isEmpty()){status.setText("Connect to a paired PC with an active session");return;}
        String rid=UUID.randomUUID().toString().replace("-","");
        try{data.put("session_id",sid);if(mutation){data.put("request_id",rid);data.put("expires_at",System.currentTimeMillis()+a.clockOffset+5000);}}catch(Exception e){return;}
        busy=true;status.setText("Working…");
        io.execute(()->{JSONObject result=null;String error="";try{if(g!=a.gen||epoch!=a.commandEpoch||!a.ready)throw new Exception("Connection changed");result=n.post(route,data,true);if(mutation&&!rid.equals(result.optString("request_id")))throw new Exception("ACK mismatch");}catch(Exception ex){error=ex instanceof Net.HttpFailure?"Rejected / "+ex.getMessage():"Request failed or result unknown — not retried";}final JSONObject r=result;final String err=error;a.ui.post(()->{busy=false;if(closed||target!=dialog||target==null||!target.isShowing())return;if(g!=a.gen||epoch!=a.commandEpoch){status.setText("Connection changed — refresh");return;}if(!err.isEmpty()){status.setText(err);return;}cb.done(r);});});
    }
    void openShare(){LinearLayout p=panel();p.addView(a.text("Enable Quick Share for this phone in PC → Operations → Daily Productivity. No automatic clipboard reading.",12,a.MUTED));EditText text=new EditText(a);text.setMinLines(3);text.setHint("Type or paste text");text.setFilters(new InputFilter[]{new InputFilter.LengthFilter(2000)});p.addView(text);TextView status=a.text("Ready",12,a.MUTED);final String[] id={""};
        button(p,"Send text to PC",()->{String t=text.getText().toString();if(t.trim().isEmpty()){text.setError("Enter text");return;}request("/productivity/share/send",a.obj("text",t),true,r->{text.setText("");status.setText("Sent to PC inbox");},status);});
        TextView received=a.text("",14,a.INK);received.setTextIsSelectable(true);
        button(p,"Get text from PC",()->request("/productivity/share/receive",a.obj(),false,r->{JSONObject msg=r.optJSONObject("message");id[0]=msg==null?"":msg.optString("id");received.setText(msg==null?"":msg.optString("text"));status.setText(msg==null?"No recent text":"Received — copy if needed");},status));
        p.addView(received);
        button(p,"Copy received text",()->{if(id[0].isEmpty()){status.setText("Get text first");return;}request("/productivity/share/receive",a.obj(),false,r->{JSONObject m=r.optJSONObject("message");if(m==null||!id[0].equals(m.optString("id"))){received.setText("");id[0]="";status.setText("Message expired or replaced");return;}((android.content.ClipboardManager)a.getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("TACTEVIO",m.optString("text")));status.setText("Copied by request");},status);});
        button(p,"Clear received text",()->{if(!id[0].isEmpty())request("/productivity/share/clear",a.obj("id",id[0]),true,r->{id[0]="";received.setText("");status.setText("Cleared");},status);});p.addView(status);show("Quick Share",p);
    }
    void openDock(){LinearLayout p=panel();p.addView(a.text("Open desktop windows only. PC must enable App Dock. No process killing or window titles.",12,a.MUTED));TextView status=a.text("Refresh to load",12,a.MUTED);LinearLayout rows=a.vertical();
        Runnable load=()->request("/productivity/dock/list",a.obj(),false,r->{rows.removeAllViews();JSONArray apps=r.optJSONArray("apps");if(apps==null)return;for(int i=0;i<apps.length();i++){JSONObject q=apps.optJSONObject(i);if(q==null)continue;String id=q.optString("id");LinearLayout card=a.vertical();card.addView(a.text(q.optString("name")+(q.optBoolean("active")?" / Active":q.optBoolean("minimized")?" / Minimized":""),14,a.INK));card.addView(a.text("CPU "+(q.isNull("cpu")?"—":q.optString("cpu")+"%")+"  •  RAM "+(q.isNull("ram_mb")?"—":q.optString("ram_mb")+" MB"),12,a.MUTED));LinearLayout row=a.horizontal();card.addView(row);for(String op:new String[]{"focus","minimize","maximize"}){TextView b=a.pill(op,()->request("/productivity/dock/action",a.obj("id",id,"op",op),true,x->status.setText(x.optBoolean("verified")?"Focus verified — refresh":"Dispatched — refresh"),status));row.addView(b,new LinearLayout.LayoutParams(0,-2,1));}rows.addView(card);}status.setText(apps.length()+" windows / refresh for CPU sample / handles expire after 60s");},status);
        button(p,"Refresh running applications",load);p.addView(status);p.addView(rows);show("Smart App Dock",p);load.run();
    }
}
