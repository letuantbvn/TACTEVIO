package vn.streamdesk.remote;
import android.app.*;
import android.os.*;
import android.content.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.concurrent.*;

final class SmartDesk {
    final MainActivity a; final SharedPreferences prefs; final SmartDeskState state=new SmartDeskState();
    final ExecutorService io=Executors.newSingleThreadExecutor();
    boolean busy=false,launchPending=true; long lastReport=-30000,lastProbe=-30000;
    SmartDesk(MainActivity a){this.a=a;prefs=a.getSharedPreferences("smart_desk_v39",0);}
    boolean fallback(){return prefs.getBoolean("fallback",true);}
    boolean preferUsb(){return prefs.getBoolean("prefer_usb",true);}
    boolean standby(){return prefs.getBoolean("standby",false);}
    boolean autoDisplay(){return prefs.getBoolean("auto_display",false);}
    boolean share(){return prefs.getBoolean("share",false);}
    boolean reminders(){return prefs.getBoolean("reminders",false);}
    int low(){return prefs.getInt("low",50);}
    int high(){return prefs.getInt("high",80);}
    JSONObject battery(){
        Intent i=a.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));if(i==null)return null;
        int l=i.getIntExtra(BatteryManager.EXTRA_LEVEL,-1),s=i.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
        if(l<0||s<=0||l>s)return null;int t=i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,Integer.MIN_VALUE);
        int status=i.getIntExtra(BatteryManager.EXTRA_STATUS,-1);
        return a.obj("level",l*100/s,"temperature",t>=-400&&t<=1000?(Object)(t/10.0):JSONObject.NULL,"charging",status==BatteryManager.BATTERY_STATUS_CHARGING||status==BatteryManager.BATTERY_STATUS_FULL,"transport",a.net!=null&&a.net.isUsb()?"USB":"LAN");
    }
    String summary(){JSONObject q=battery();if(q==null)return "PHONE —";return "PHONE "+q.optInt("level")+"%"+(q.optBoolean("charging")?" / CHG":"")+" / "+(q.isNull("temperature")?"—":q.optString("temperature")+"°C");}
    void connected(){
        if(launchPending&&autoDisplay()&&!a.suspended){launchPending=false;a.ui.post(()->{if(a.ready&&!a.suspended&&!a.closed&&!a.isFinishing()&&!a.getSystemService(android.app.KeyguardManager.class).isKeyguardLocked())a.openDisplay();});}
    }
    void launchRequested(){launchPending=true;if(a.ready)connected();}
    final Runnable tick=new Runnable(){public void run(){
        if(a.closed||a.suspended)return;long now=SystemClock.elapsedRealtime();
        JSONObject q=battery();
        if(q!=null&&reminders()){int alert=state.battery(q.optInt("level"),q.optBoolean("charging"),q.optDouble("temperature",Double.NaN),low(),high());if(alert!=0)Toast.makeText(a,alert==3?"Phone battery temperature high":alert==2?"Battery upper limit reached; consider unplugging":"Battery low; reconnect charger",Toast.LENGTH_LONG).show();}
        Net n=a.net;long g=a.gen;String sid=a.sessionId;
        if(!busy&&a.ready&&n!=null&&!sid.isEmpty()&&share()&&q!=null&&now-lastReport>=30000){
            busy=true;lastReport=now;try{q.put("session_id",sid);}catch(Exception ignored){}
            io.execute(()->{try{if(a.gen==g&&a.ready&&share())n.post("/phone/health",q,true);}catch(Exception ignored){}finally{a.ui.post(()->busy=false);}});
        }else if(!busy&&a.ready&&n!=null&&!n.isUsb()&&fallback()&&preferUsb()&&now-lastProbe>=15000&&a.commands.getActiveCount()==0&&a.commands.getQueue().isEmpty()){
            lastProbe=now;busy=true;
            io.execute(()->{Net candidate=null;try{JSONObject r=a.vault.selected();if(r!=null&&n.pin.equals(r.optString("pin"))&&r.optBoolean("usb_verified")&&!r.optString("server_id").isEmpty()){
                Net usb=new Net("127.0.0.1",Net.USB_PORT,n.pin,n.token);JSONObject hello=usb.post("/ping",new JSONObject(),true);if(r.optString("server_id").equals(hello.optString("server_id")))candidate=usb;}}catch(Exception ignored){}final Net found=candidate;
                a.ui.post(()->{busy=false;if(found!=null&&g==a.gen&&a.ready&&!a.suspended&&a.commands.getActiveCount()==0&&a.commands.getQueue().isEmpty()&&fallback()&&preferUsb())a.connect(found);});});
        }
        a.ui.postDelayed(this,5000);
    }};
    void start(){a.ui.removeCallbacks(tick);a.ui.post(tick);}
    void stop(){a.ui.removeCallbacks(tick);}
    void close(){stop();io.shutdownNow();}
    void settings(){
        LinearLayout l=a.vertical();l.setPadding(a.dp(16),a.dp(8),a.dp(16),a.dp(8));TextView status=a.text(summary(),15,a.INK);l.addView(status);
        CheckBox fb=check(l,"Automatic USB / LAN fallback",fallback()),prefer=check(l,"Prefer USB when available",preferUsb()),auto=check(l,"Open Display on connection / app launch",autoDisplay()),sleep=check(l,"Power standby after 30 seconds offline",standby()),report=check(l,"Share battery status with paired PC",share()),remind=check(l,"Battery and temperature reminders",reminders());
        EditText low=new EditText(a),high=new EditText(a);low.setInputType(2);high.setInputType(2);low.setText(""+low());high.setText(""+high());l.addView(a.text("Low / high battery reminder (%)",12,a.INK));l.addView(low);l.addView(high);
        l.addView(a.text("Standby lets Android sleep normally; no PIN bypass. Reminders do not control charging.",12,a.MUTED));ScrollView scroll=new ScrollView(a);scroll.addView(l);
        AlertDialog d=new AlertDialog.Builder(a).setTitle("Smart Desk Experience").setView(scroll).setNegativeButton("Cancel",null).setPositiveButton("Save",null).create();d.show();d.getButton(-1).setOnClickListener(v->{try{int lo=Integer.parseInt(low.getText().toString()),hi=Integer.parseInt(high.getText().toString());if(lo<5||hi>100||hi-lo<10)throw new IllegalArgumentException();
            boolean wasShare=share();prefs.edit().putBoolean("fallback",fb.isChecked()).putBoolean("prefer_usb",prefer.isChecked()).putBoolean("auto_display",auto.isChecked()).putBoolean("standby",sleep.isChecked()).putBoolean("share",report.isChecked()).putBoolean("reminders",remind.isChecked()).putInt("low",lo).putInt("high",hi).apply();
            if(wasShare&&!share()&&a.ready&&a.net!=null&&!a.sessionId.isEmpty()){Net n=a.net;String sid=a.sessionId;long g=a.gen;io.execute(()->{try{if(g==a.gen&&!share())n.post("/phone/health",a.obj("session_id",sid,"disabled",true),true);}catch(Exception ignored){}});}
            lastReport=-30000;state.lastAlert=0;d.dismiss();}catch(Exception e){low.setError("5–90%, at least 10% below upper limit");}});
    }
    CheckBox check(LinearLayout l,String label,boolean value){CheckBox b=new CheckBox(a);b.setText(label);b.setChecked(value);l.addView(b);return b;}
}
