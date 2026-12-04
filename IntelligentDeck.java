package vn.streamdesk.remote;
import android.app.*;
import android.os.*;
import android.content.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;
import java.util.concurrent.*;

final class IntelligentDeck {
    final MainActivity a;final SharedPreferences prefs;final ExecutorService io=Executors.newSingleThreadExecutor();
    final ContextState workspace=new ContextState(),display=new ContextState();
    JSONObject state=new JSONObject();long gen=-1,lastGood=0,lastTouch=SystemClock.elapsedRealtime();boolean busy=false,closed=false;
    AlertDialog dialog;LinearLayout rows;TextView heading;boolean offlineEvent=false,wasOnline=false;long offlineAt=0;
    String unreadEpoch="",device="",renderKey="";long readThrough=0;boolean touching=false;
    IntelligentDeck(MainActivity a){this.a=a;prefs=a.getSharedPreferences("intelligent_deck_v40",0);}
    boolean auto(){return prefs.getBoolean("context",true);}
    boolean fresh(){return a.ready&&gen==a.gen&&SystemClock.elapsedRealtime()-lastGood<12000&&lastGood>0;}
    boolean armed(){return fresh()&&state.optBoolean("armed");}
    JSONObject context(String name){JSONObject c=state.optJSONObject("context");return c==null?null:c.optJSONObject(name);}
    void touch(){lastTouch=SystemClock.elapsedRealtime();}
    void invalidate(){state=new JSONObject();lastGood=0;renderKey="";render();}
    boolean displayShowing(){return a.deskDisplay!=null&&a.deskDisplay.dialog!=null&&a.deskDisplay.dialog.isShowing();}
    boolean safe(){return !a.suspended&&!a.closed&&a.hasWindowFocus()&&!displayShowing()&&!touching&&a.editing.isEmpty()&&a.commands.getActiveCount()==0&&a.commands.getQueue().isEmpty()&&dialog==null;}
    String legacy="";
    void applyWorkspace(){
        if(!auto())return;
        if(!armed()){
            if(state.optBoolean("armed")||!safe()||SystemClock.elapsedRealtime()-lastTouch<ContextState.QUIET||!a.ready||a.active.isEmpty()||legacy.equals(a.active))return;
            legacy=a.active;
            for(int i=0;i<a.pages.length();i++){JSONObject p=a.pages.optJSONObject(i);if(p==null||!legacy.equals(p.optString("name")))continue;
                JSONObject current=a.pages.optJSONObject(a.page);String pack=p.optString("pack_app"),exe=p.optString("app");boolean same=current!=null&&(!pack.isEmpty()&&pack.equals(current.optString("pack_app"))||!exe.isEmpty()&&exe.equalsIgnoreCase(current.optString("app")));
                if(!same&&a.page!=i){a.page=i;a.currentPageId=a.rootPageId(p);a.render();}return;}return;
        }JSONObject c=context("workspace");if(c==null)return;
        String id=c.optString("id"),epoch=state.optString("epoch"),target=c.optString("target");
        if(!workspace.canApply(epoch,id,SystemClock.elapsedRealtime(),lastTouch,safe()))return;
        for(int i=0;i<a.pages.length();i++){JSONObject p=a.pages.optJSONObject(i);if(p!=null&&target.equals(p.optString("name"))){
            workspace.applied(id);if(a.page!=i){a.page=i;a.currentPageId=a.rootPageId(p);a.render();}return;}}
    }
    void applyDisplay(DeskDisplay d,long now){
        if(!armed()||!auto())return;JSONObject c=context("display");if(c==null)return;
        String id=c.optString("id"),epoch=state.optString("epoch"),target=c.optString("target");
        boolean safe=!d.lock.locked&&!d.pagePending&&!d.touchDown&&!d.swallowGesture&&d.popup==null&&d.root.hasWindowFocus()&&!a.suspended;
        if(!display.canApply(epoch,id,now,d.lastTouch,safe))return;
        JSONArray pages=d.layout.optJSONArray("pages");if(pages==null)return;
        for(int i=0;i<pages.length();i++){JSONObject p=pages.optJSONObject(i);if(p!=null&&target.equals(p.optString("name"))){
            display.applied(id);if(d.page!=i){d.page=i;d.rebuild();d.applyLock();d.persistLock();}return;}}
    }
    boolean dim(DeskDisplay d,long now){return auto()&&armed()&&context("dim")!=null&&now-d.lastTouch>=ContextState.QUIET&&!d.touchDown&&!d.swallowGesture&&d.popup==null&&d.root.hasWindowFocus();}
    void refresh(){
        if(closed||a.suspended)return;long now=SystemClock.elapsedRealtime();
        if(gen!=a.gen){gen=a.gen;state=new JSONObject();lastGood=0;String pin=a.net==null?"":a.net.pin;if(!pin.equals(device)){device=pin;unreadEpoch="";readThrough=0;workspace.reset("");display.reset("");legacy="";offlineEvent=false;wasOnline=false;offlineAt=0;}}
        if(a.ready){wasOnline=true;offlineAt=0;}
        else if(wasOnline){if(offlineAt==0)offlineAt=now;if(now-offlineAt>=10000){offlineEvent=true;wasOnline=false;}}
        if(!busy&&a.ready&&a.net!=null&&!a.sessionId.isEmpty()){
            Net n=a.net;long g=a.gen;String sid=a.sessionId;busy=true;
            io.execute(()->{JSONObject result=null;try{result=n.post("/intelligent/state",a.obj("session_id",sid),true);}catch(Exception ignored){}final JSONObject r=result;
                a.ui.post(()->{busy=false;if(closed||a.suspended||g!=a.gen||n!=a.net||!a.ready||!sid.equals(a.sessionId)||r==null)return;
                    state=r;lastGood=SystemClock.elapsedRealtime();String epoch=r.optString("epoch");if(!epoch.equals(unreadEpoch)){unreadEpoch=epoch;readThrough=0;}applyWorkspace();render();});});
        }
        applyWorkspace();render();
    }
    final Runnable tick=new Runnable(){public void run(){if(closed||a.suspended)return;refresh();a.ui.postDelayed(this,4000);}};
    void start(){a.ui.removeCallbacks(tick);a.ui.postDelayed(tick,250);}
    void stop(){touching=false;lastGood=0;a.ui.removeCallbacks(tick);if(dialog!=null)dialog.dismiss();}
    void close(){closed=true;stop();io.shutdownNow();}
    int unread(){JSONArray es=state.optJSONArray("events");int count=0;if(es!=null)for(int i=0;i<es.length();i++){JSONObject e=es.optJSONObject(i);if(e!=null&&e.optLong("id",0)>readThrough)count++;}return count;}
    void markRead(){JSONArray es=state.optJSONArray("events");if(es!=null)for(int i=0;i<es.length();i++){JSONObject e=es.optJSONObject(i);if(e!=null)readThrough=Math.max(readThrough,e.optLong("id",0));}offlineEvent=false;render();}
    void render(){
        if(a.alertsButton!=null){int n=unread()+(offlineEvent?1:0);String label=n>0?"Alerts "+n:"Alerts";if(!label.contentEquals(a.alertsButton.getText()))a.alertsButton.setText(label);}
        if(dialog==null||!dialog.isShowing()||rows==null)return;
        heading.setText((armed()?"RULES ACTIVE":a.ready?"RULES INACTIVE / UNAVAILABLE":"PC OFFLINE")+"  •  "+unread()+" unread");
        String key=state.optString("epoch")+"|"+state.optString("events")+"|"+offlineEvent;if(key.equals(renderKey))return;renderKey=key;
        rows.removeAllViews();if(offlineEvent)rows.addView(a.text("Connection lost — PC offline for 10 seconds",14,a.ACCENT));
        JSONArray es=state.optJSONArray("events");if(es!=null)for(int i=es.length()-1;i>=0;i--){
            JSONObject e=es.optJSONObject(i);if(e==null)continue;String stamp=new java.text.SimpleDateFormat("HH:mm:ss",Locale.getDefault()).format(new Date(e.optLong("at")));
            TextView t=a.text(stamp+"  "+e.optString("title")+" / "+e.optString("action"),14,e.optString("severity").equals("warning")?a.ACCENT:a.INK);t.setPadding(0,a.dp(8),0,a.dp(8));rows.addView(t);}
        if(rows.getChildCount()==0)rows.addView(a.text("No recent events",14,a.MUTED));
    }
    void show(){
        if(dialog!=null)dialog.dismiss();renderKey="";LinearLayout p=a.vertical();p.setPadding(a.dp(16),a.dp(8),a.dp(16),a.dp(8));
        heading=a.text("",14,a.ACCENT);p.addView(heading);
        CheckBox enable=new CheckBox(a);enable.setText("Allow automatic workspace / display / dim");enable.setChecked(auto());enable.setOnCheckedChangeListener((v,on)->{prefs.edit().putBoolean("context",on).apply();touch();});p.addView(enable);
        p.addView(a.text("Context changes wait for 15 seconds without interaction. Locked Display blocks page changes. Notifications are in-app only.",12,a.MUTED));
        TextView mark=a.pill("Mark all read",()->markRead());p.addView(mark);rows=a.vertical();ScrollView scroll=new ScrollView(a);scroll.addView(rows);p.addView(scroll,new LinearLayout.LayoutParams(-1,a.dp(320)));
        dialog=new AlertDialog.Builder(a).setTitle("Notification Center").setView(p).setPositiveButton("Close",null).create();dialog.setOnDismissListener(d->{dialog=null;rows=null;heading=null;touch();});dialog.show();render();refresh();
    }
}
