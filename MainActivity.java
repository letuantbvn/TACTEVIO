package vn.streamdesk.remote;
import android.app.*;
import android.os.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;
import java.util.concurrent.*;
import java.io.*;
import javax.net.ssl.SSLSocket;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;

public class MainActivity extends Activity {
    int BG=0xff111216,PANEL=0xff1d1f24,INK=0xfff4f5f7,MUTED=0xff9ca3af,ACCENT=0xfff1a85d,KEY=0xff17191d,EDGE=0xff363940;
    Typeface regular,bold,semi;
    DeviceVault vault; boolean fullscreen=false;
    FleetCenter fleetCenter; DeskDisplay deskDisplay; SmartDesk smart; Productivity productivity; IntelligentDeck intelligent;
    void openDisplay(){if(deskDisplay!=null&&deskDisplay.dialog!=null&&deskDisplay.dialog.isShowing())return;deskDisplay=new DeskDisplay(this);deskDisplay.show();}
    @Override protected void onNewIntent(Intent intent){super.onNewIntent(intent);setIntent(intent);if(smart!=null&&intent.getBooleanExtra("desk_display",false))smart.launchRequested();}
    void fleet(){try{if(fleetCenter!=null)fleetCenter.close();fleetCenter=new FleetCenter(this);fleetCenter.show();}catch(Exception e){if(fleetCenter!=null)fleetCenter.close();status("Fleet unavailable",false);}}
    enum ConnectionState {IDLE,DISCOVERING,CONNECTING,VERIFYING,AUTHENTICATING,SYNCING,CONNECTED,RECONNECTING,OFFLINE,AUTH_REQUIRED,TRUST_ERROR,PERMISSION_DENIED}
    volatile ConnectionState connectionState=ConnectionState.IDLE;
    volatile String sessionId="";volatile long clockOffset=0,commandEpoch=0;
    volatile boolean suspended=false,manualDisconnect=false;
    Future<?> eventTask;android.net.ConnectivityManager connectivity;android.net.ConnectivityManager.NetworkCallback networkCallback;
    AlertDialog cameraDialog;final ArrayDeque<String> connectionHistory=new ArrayDeque<>();
    final ThreadPoolExecutor commands=new ThreadPoolExecutor(1,1,0L,TimeUnit.MILLISECONDS,new ArrayBlockingQueue<Runnable>(40),new ThreadPoolExecutor.AbortPolicy());
    void transition(ConnectionState state,String detail){connectionState=state;if(state!=ConnectionState.CONNECTED)ready=false;status(state.name().replace('_',' ')+" / "+detail,state==ConnectionState.CONNECTED);String entry=state.name();if(connectionHistory.isEmpty()||!entry.equals(connectionHistory.peekLast())){connectionHistory.add(entry);while(connectionHistory.size()>60)connectionHistory.removeFirst();}}
    void clearCommands(){if(intelligent!=null)intelligent.invalidate();obsState=new JSONObject();bridgeStates=new JSONObject();truckState=new JSONObject();integrationControl=null;obsUpdated=0;ready=false;sessionId="";commandEpoch++;commands.getQueue().clear();editing.clear();sentAt.clear();}
    void stopConnection(boolean manual){manualDisconnect=manual;gen++;clearCommands();if(eventTask!=null)eventTask.cancel(true);closeSocket();transition(ConnectionState.OFFLINE,manual?"Disconnected":"App paused");}
    Net fromRecord(JSONObject q)throws Exception{return new Net(q.getString("host"),q.optInt("port",8765),q.getString("pin"),q.getString("token"));}
    void connectUSB(JSONObject q){try{connect(new Net("127.0.0.1",Net.USB_PORT,q.getString("pin"),q.getString("token")));}catch(Exception e){status("USB endpoint unavailable",false);}}
    void connectLAN(JSONObject q){try{String host=q.optString("lan_host",q.optString("host"));int port=q.optInt("lan_port",q.optInt("port",8765));if(!validIP(host))throw new Exception();connect(new Net(host,port,q.getString("pin"),q.getString("token")));}catch(Exception e){status("No saved LAN endpoint. Use Discover PCs or pair again.",false);discover();}}
    boolean validEndpoint(String host,int port){return port>=1&&port<=65535&&(validIP(host)||("127.0.0.1".equals(host)&&port==Net.USB_PORT));}
    File cacheFile(String pin){if(!pin.matches("[0-9a-f]{64}"))throw new IllegalArgumentException("Invalid pin");return new File(getFilesDir(),"deck_"+pin+".json");}
    void saveCache(String pin,JSONArray data){try{byte[] bytes=data.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);if(bytes.length>12000000)return;android.util.AtomicFile f=new android.util.AtomicFile(cacheFile(pin));FileOutputStream out=f.startWrite();try{out.write(bytes);f.finishWrite(out);}catch(Exception e){f.failWrite(out);}}catch(Exception ignored){}}
    JSONArray loadCache(String pin){try{android.util.AtomicFile f=new android.util.AtomicFile(cacheFile(pin));if(f.getBaseFile().length()>12000000)return new JSONArray();return new JSONArray(new String(f.readFully(),java.nio.charset.StandardCharsets.UTF_8));}catch(Exception e){return new JSONArray();}}
    void networkMonitor(){try{connectivity=(android.net.ConnectivityManager)getSystemService(CONNECTIVITY_SERVICE);
        networkCallback=new android.net.ConnectivityManager.NetworkCallback(){android.net.Network current;
            public void onAvailable(android.net.Network n){boolean changed=current==null||!current.equals(n);current=n;if(changed&&connectionState==ConnectionState.RECONNECTING)networkChanged();}
            public void onLost(android.net.Network n){if(n.equals(current)){current=null;networkChanged();}}
        };
        if(Build.VERSION.SDK_INT>=24)connectivity.registerDefaultNetworkCallback(networkCallback);
        else connectivity.registerNetworkCallback(new android.net.NetworkRequest.Builder().addTransportType(android.net.NetworkCapabilities.TRANSPORT_WIFI).addTransportType(android.net.NetworkCapabilities.TRANSPORT_ETHERNET).build(),networkCallback);
    }catch(Exception ignored){networkCallback=null;}}
    void networkChanged(){ui.post(()->{if(!closed&&!suspended&&!manualDisconnect&&net!=null&&!net.isUsb()&&connectionState!=ConnectionState.TRUST_ERROR&&connectionState!=ConnectionState.AUTH_REQUIRED&&connectionState!=ConnectionState.PERMISSION_DENIED){Net n=net;clearCommands();connect(n);}});}
    @Override protected void onStart(){super.onStart();if(smart!=null)smart.start();if(productivity!=null)productivity.start();if(intelligent!=null)intelligent.start();if(suspended){suspended=false;if(net!=null&&!manualDisconnect&&connectionState!=ConnectionState.AUTH_REQUIRED&&connectionState!=ConnectionState.TRUST_ERROR&&connectionState!=ConnectionState.PERMISSION_DENIED)connect(net);}for(DynamicWidgetView v:dynamicViews.values())if(v.type.equals("clock")){ui.post(dynamicClockTick);break;}}
    @Override protected void onStop(){ui.removeCallbacks(dynamicClockTick);if(smart!=null)smart.stop();if(productivity!=null)productivity.stop();if(intelligent!=null)intelligent.stop();super.onStop();if(fleetCenter!=null)fleetCenter.close();if(cameraDialog!=null)cameraDialog.dismiss();suspended=true;if(connectionState!=ConnectionState.AUTH_REQUIRED&&connectionState!=ConnectionState.TRUST_ERROR&&connectionState!=ConnectionState.PERMISSION_DENIED)stopConnection(manualDisconnect);}

    final Map<String,Dial> dials=new HashMap<>(); final Map<String,SeekBar> sliders=new HashMap<>();final Map<String,String> targets=new HashMap<>();
    final Map<String,DynamicWidgetView> dynamicViews=new HashMap<>();final Map<String,ArrayDeque<Float>> dynamicHistory=new HashMap<>();
    final Set<String> editing=new HashSet<>();final Map<String,Long> sentAt=new HashMap<>();
    final ArrayDeque<float[]> samples=new ArrayDeque<>();
    long latency=-1; float swipeX,swipeY; boolean swipeTracking;
    void theme(JSONObject p){JSONObject t=p==null?null:p.optJSONObject("theme");if(t==null)t=new JSONObject();BG=col(t,"background",0xff111216);KEY=col(t,"surface",0xff17191d);INK=col(t,"text",0xfff4f5f7);EDGE=col(t,"border",0xff363940);ACCENT=col(t,"accent",0xfff1a85d);root.setBackgroundColor(BG);}
    int col(JSONObject t,String key,int fallback){try{return Color.parseColor(t.optString(key));}catch(Exception e){return fallback;}}
    void setFullscreen(){fullscreen=!fullscreen;getWindow().getDecorView().setSystemUiVisibility(fullscreen?5894:0);}
    void diagnostics(){Net n=net;if(n==null){status("No paired PC",false);return;}long g=gen;worker.execute(()->{
        ArrayList<Long> ms=new ArrayList<>();String failure="";String version="";
        for(int i=0;i<5&&g==gen;i++){long start=SystemClock.elapsedRealtime();try{JSONObject r=n.post("/ping",obj());version=r.optString("version");ms.add(SystemClock.elapsedRealtime()-start);}catch(Exception e){failure=e instanceof Net.HttpFailure?"HTTP "+((Net.HttpFailure)e).status:e.getClass().getSimpleName();break;}}
        long mean=0,jitter=0;for(long x:ms)mean+=x;if(!ms.isEmpty())mean/=ms.size();for(int i=1;i<ms.size();i++)jitter+=Math.abs(ms.get(i)-ms.get(i-1));if(ms.size()>1)jitter/=(ms.size()-1);
        String report="TACTEVIO 4.0.2 / Diagnostics\\nServer version: "+version+"\\nHTTPS samples: "+ms.size()+"\\nMean RTT: "+(ms.isEmpty()?"—":mean+" ms")+"\\nMean successive RTT difference: "+(ms.size()<2?"—":jitter+" ms")+"\\nFailure: "+(failure.isEmpty()?"none":failure)+"\\nTLS pin validation: "+(ms.isEmpty()?"not confirmed":"passed")+"\\nNo IP, token, QR or action data included.";
        ui.post(()->{if(g!=gen||closed)return;String full=report+"\\nState: "+connectionState+"\\nHistory: "+connectionHistory.toString();new AlertDialog.Builder(this).setTitle("Connection diagnostics").setMessage(full).setNegativeButton("Close",null).setPositiveButton("Share redacted",(d,i)->{Intent intent=new Intent(Intent.ACTION_SEND);intent.setType("text/plain");intent.putExtra(Intent.EXTRA_TEXT,full);startActivity(Intent.createChooser(intent,"Share diagnostics"));}).show();});
    });}
    void choosePC(){try{JSONArray a=vault.read();ArrayList<JSONObject> records=new ArrayList<>();for(int i=0;i<a.length();i++)records.add(a.getJSONObject(i));Collections.sort(records,(x,y)->Boolean.compare(y.optBoolean("favorite"),x.optBoolean("favorite")));
        LinearLayout content=vertical();content.setPadding(dp(14),dp(8),dp(14),dp(8));ScrollView sc=new ScrollView(this);sc.addView(content);AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Device Manager / Saved PCs").setView(sc).setNegativeButton("Close",null).create();
        for(JSONObject q:records){String pin=q.getString("pin");boolean selected=net!=null&&pin.equals(net.pin);LinearLayout card=vertical();card.setPadding(dp(10),dp(8),dp(10),dp(8));card.setBackground(outline(PANEL,selected?ACCENT:EDGE,10));
            TextView name=text((q.optBoolean("favorite")?"★ ":"")+q.optString("name"),16,INK);name.setTypeface(semi);card.addView(name);card.addView(text(("127.0.0.1".equals(q.optString("host"))?"USB":q.optString("host")+":"+q.optInt("port",8765))+"  /  "+(selected?connectionState.name():"Saved • status unknown"),12,MUTED));
            LinearLayout actions=horizontal();add(actions,pill("Connect",()->{try{dialog.dismiss();getPreferences(0).edit().putString("selected_pin",pin).apply();connect(fromRecord(q));}catch(Exception e){status("Saved device invalid",false);}}));
            add(actions,pill("Manage",()->{dialog.dismiss();managePC(q);}));card.addView(actions);LinearLayout transports=horizontal();TextView usb=pill("USB",()->{dialog.dismiss();connectUSB(q);});TextView lan=pill("Wi-Fi / LAN",()->{dialog.dismiss();connectLAN(q);});transports.addView(usb,new LinearLayout.LayoutParams(0,-2,1));transports.addView(lan,new LinearLayout.LayoutParams(0,-2,1));card.addView(transports);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,0,0,dp(8));content.addView(card,lp);
        }
        if(net!=null)add(content,pill("Disconnect active PC",()->{dialog.dismiss();stopConnection(true);}));
        add(content,iconPill("Pair another PC","key-outline",()->{dialog.dismiss();setup();}));add(content,iconPill("Discover PCs","hotspot-outline",()->{dialog.dismiss();discover();}));
        dialog.show();
    }catch(Exception e){status("Device vault unavailable — credentials not erased",false);}}
    void managePC(JSONObject q){String pin=q.optString("pin");new AlertDialog.Builder(this).setTitle(q.optString("name")).setItems(new String[]{"Rename",q.optBoolean("favorite")?"Remove favorite":"Add favorite","Edit IP and port","Wake-on-LAN","Forget device"},(d,i)->{
        try{if(i==0){EditText name=new EditText(this);name.setText(q.optString("name"));new AlertDialog.Builder(this).setTitle("Rename PC").setView(name).setPositiveButton("Save",(x,z)->{try{String n=name.getText().toString().trim();if(!n.isEmpty())vault.edit(pin,n.substring(0,Math.min(80,n.length())),null,false);choosePC();}catch(Exception e){status("Save failed",false);}}).setNegativeButton("Cancel",null).show();}
        else if(i==1){vault.edit(pin,null,!q.optBoolean("favorite"),false);choosePC();}
        else if(i==2){LinearLayout form=vertical();EditText h=new EditText(this),port=new EditText(this);h.setText(q.optString("host"));port.setText(String.valueOf(q.optInt("port",8765)));form.addView(h);form.addView(port);new AlertDialog.Builder(this).setTitle("Verified PC endpoint").setView(form).setNegativeButton("Cancel",null).setPositiveButton("Verify & connect",(x,z)->{try{String host=h.getText().toString().trim();int p=Integer.parseInt(port.getText().toString());if(!validIP(host))throw new Exception();Net n=new Net(host,p,pin,q.getString("token"));long g=gen;worker.execute(()->{try{JSONObject r=n.post("/ping",obj());ui.post(()->{if(g!=gen)return;try{vault.put(host,p,pin,n.token,q.optString("name"),r.optString("server_id"));connect(n);}catch(Exception e){status("Save failed",false);}});}catch(Exception e){ui.post(()->status("Endpoint could not be verified",false));}});}catch(Exception e){status("Invalid endpoint",false);}}).show();}
        else if(i==3)wake();
        else new AlertDialog.Builder(this).setTitle("Forget this PC?").setMessage("Removes local credential and cached deck. Revoke the phone on PC Companion too.").setNegativeButton("Cancel",null).setPositiveButton("Forget",(x,z)->{try{if(net!=null&&pin.equals(net.pin)){stopConnection(true);net=null;pages=new JSONArray();page=0;currentPageId="";render();}vault.edit(pin,null,null,true);new android.util.AtomicFile(cacheFile(pin)).delete();choosePC();}catch(Exception e){status("Forget failed",false);}}).show();
        }catch(Exception e){status("Device update failed",false);}
    }).setNegativeButton("Close",null).show();}
    void syncVolume(JSONObject m){JSONObject a=m.optJSONObject("audio");if(a==null)return;JSONArray ss=a.optJSONArray("sessions");for(String id:targets.keySet()){if(editing.contains(id)||SystemClock.elapsedRealtime()-(sentAt.containsKey(id)?sentAt.get(id):0L)<3000)continue;String target=targets.get(id);int value=-1;if(target.equals("master"))value=a.optInt("master",-1);else if(ss!=null)for(int j=0;j<ss.length();j++){JSONObject q=ss.optJSONObject(j);if(q!=null&&target.equalsIgnoreCase(q.optString("name"))){value=q.optInt("volume",-1);break;}}if(value<0)continue;controlValues.put(id,value);if(dials.containsKey(id)){Dial d=dials.get(id);d.value=value;d.invalidate();}if(sliders.containsKey(id))sliders.get(id).setProgress(value);}}
    void dashboard(){
        LinearLayout l=vertical();l.setPadding(dp(16),dp(8),dp(16),dp(8));
        TextView summary=text("",15,INK);summary.setTypeface(semi);l.addView(summary);
        TextView network=text("",12,ACCENT);network.setPadding(0,dp(5),0,dp(4));l.addView(network);
        View chart=new View(this){
            Paint p=new Paint(3);
            protected void onDraw(Canvas c){
                super.onDraw(c);ArrayList<float[]> data=new ArrayList<>(samples);
                float left=dp(25),right=getWidth()-dp(8),top=dp(8),bottom=getHeight()-dp(17);
                p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(dp(1));p.setColor(EDGE);
                for(int g=0;g<=4;g++){float y=top+(bottom-top)*g/4f;c.drawLine(left,y,right,y,p);}
                int[] colors={0xff77cba0,0xff68bbda,0xffa394eb};
                for(int k=0;k<3;k++){
                    p.setColor(colors[k]);p.setStrokeWidth(dp(2));
                    for(int i=1;i<data.size();i++){
                        float a=data.get(i-1)[k],b=data.get(i)[k];
                        if(a>=0&&b>=0){
                            float x1=left+(right-left)*(i-1)/Math.max(1,data.size()-1);
                            float x2=left+(right-left)*i/Math.max(1,data.size()-1);
                            c.drawLine(x1,bottom-(bottom-top)*a/100f,x2,bottom-(bottom-top)*b/100f,p);
                        }
                    }
                }
            }
        };
        chart.setBackground(outline(PANEL,EDGE,8));l.addView(chart,new LinearLayout.LayoutParams(-1,dp(145)));
        l.addView(text("CPU (green)  /  RAM (blue)  /  GPU (purple)  •  120-second history",10,MUTED));
        View netChart=new View(this){
            Paint p=new Paint(3);
            protected void onDraw(Canvas c){
                super.onDraw(c);ArrayList<float[]> data=new ArrayList<>(samples);
                float left=dp(25),right=getWidth()-dp(8),top=dp(8),bottom=getHeight()-dp(17),max=1f;
                for(float[] row:data)max=Math.max(max,Math.max(row[3],row[4]));
                max=Math.max(1f,max*1.15f);
                p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(dp(1));p.setColor(EDGE);
                for(int g=0;g<=4;g++){float y=top+(bottom-top)*g/4f;c.drawLine(left,y,right,y,p);}
                int[] colors={0xff68bbda,0xff77cba0};
                for(int k=3;k<=4;k++){
                    p.setColor(colors[k-3]);p.setStrokeWidth(dp(2));
                    for(int i=1;i<data.size();i++){
                        float a=data.get(i-1)[k],b=data.get(i)[k];
                        float x1=left+(right-left)*(i-1)/Math.max(1,data.size()-1);
                        float x2=left+(right-left)*i/Math.max(1,data.size()-1);
                        c.drawLine(x1,bottom-(bottom-top)*a/max,x2,bottom-(bottom-top)*b/max,p);
                    }
                }
            }
        };
        netChart.setBackground(outline(PANEL,EDGE,8));l.addView(netChart,new LinearLayout.LayoutParams(-1,dp(115)));
        l.addView(text("NETWORK  /  RX (blue)  •  TX (green)  /  Mbps",10,MUTED));
        TextView system=text("",11,MUTED);system.setPadding(0,dp(6),0,dp(4));l.addView(system);
        ScrollView scroll=new ScrollView(this);scroll.addView(l);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Professional Dashboard").setView(scroll).setPositiveButton("Close",null).create();
        Handler handler=new Handler(Looper.getMainLooper());
        Runnable refresh=new Runnable(){public void run(){
            if(!dialog.isShowing())return;
            summary.setText("CPU "+metric("cpu")+"   RAM "+metric("ram")+"   GPU "+metric("gpu")+"   Disk "+metric("disk"));
            double rx=monitor.optDouble("network_rx_bps",0)*8.0/1000000.0;
            double tx=monitor.optDouble("network_tx_bps",0)*8.0/1000000.0;
            String rtt=monitor.isNull("network_latency_ms")?"—":String.format(Locale.US,"%.1f ms",monitor.optDouble("network_latency_ms"));
            network.setText(String.format(Locale.US,"RX %.2f Mbps   •   TX %.2f Mbps   •   Gateway RTT %s   •   %s",rx,tx,rtt,monitor.optString("network_state","unknown").toUpperCase(Locale.US)));
            double read=monitor.optDouble("disk_read_bps",0)/1000000.0,write=monitor.optDouble("disk_write_bps",0)/1000000.0;
            system.setText("RAM "+monitor.optString("ram_used_gb","—")+" / "+monitor.optString("ram_total_gb","—")+" GB   •   Disk I/O "+String.format(Locale.US,"R %.2f / W %.2f MB/s",read,write)+"   •   Uptime "+monitor.optLong("uptime_s",0)+" s   •   PC processes "+monitor.optInt("process_count",0));
            chart.invalidate();netChart.invalidate();handler.postDelayed(this,1000);
        }};
        dialog.setOnShowListener(v->handler.post(refresh));
        dialog.setOnDismissListener(v->handler.removeCallbacks(refresh));
        dialog.show();
    }
    final Map<String,Bitmap> icons=new HashMap<>();
    final Map<String,Integer> controlValues=new HashMap<>();
    GradientDrawable keyBg(){GradientDrawable d=new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,new int[]{0xff2b2d33,KEY,BG});d.setCornerRadius(dp(11));d.setStroke(dp(1),EDGE);return d;}
    GradientDrawable outline(int color,int stroke,int radius){GradientDrawable d=bg(color,radius);d.setStroke(dp(1),stroke);return d;}
    Bitmap basil(String name){if(name==null||!name.matches("[a-z0-9-]+"))name="apps-outline";Bitmap b=icons.get(name);if(b!=null)return b;try(InputStream in=getAssets().open("icons/"+name+".png")){b=BitmapFactory.decodeStream(in);icons.put(name,b);return b;}catch(Exception ex){if(!name.equals("apps-outline"))return basil("apps-outline");return null;}}
    String iconName(JSONObject b){String n=b.optString("icon");if(n.matches("[a-z0-9-]+-(outline|solid)"))return n;String id=b.optString("id");String[] ids={"play","prev","next","mute","down","up","calc","note","copy","paste","save","undo","desktop","explorer","web","selectcopy","pro_cpu","pro_ram","pro_gpu","pro_master","pro_knob","pro_audio","pro_media","pro_office"};String[] names={"play","skip-prev","skip-next","volume-off","volume-down","volume-up","dialpad","document","copy","clipboard","save","reply","desktop","folder-open","google","checked-box","processor","server","chart-pie","volume-up","settings-adjust","headphone","music","folder"};for(int i=0;i<ids.length;i++)if(ids[i].equals(id))return names[i]+"-outline";String kind=b.optString("kind");return kind.equals("folder")?"folder-outline":kind.equals("audio")?"headphone-outline":"apps-outline";}
    ImageView glyph(String n,int size){ImageView im=new ImageView(this);im.setImageBitmap(basil(n));im.setScaleType(ImageView.ScaleType.FIT_CENTER);im.setLayoutParams(new LinearLayout.LayoutParams(dp(size),dp(size)));return im;}
    TextView iconPill(String label,String icon,Runnable action){TextView t=pill(label,action);Bitmap b=basil(icon);if(b!=null){android.graphics.drawable.BitmapDrawable d=new android.graphics.drawable.BitmapDrawable(getResources(),b);d.setBounds(0,0,dp(19),dp(19));t.setCompoundDrawables(d,null,null,null);t.setCompoundDrawablePadding(dp(6));}return t;}
    void credits(){new AlertDialog.Builder(this).setTitle("About TACTEVIO").setMessage("Basil icons by Craftwork — CC BY 4.0. Recolored and rasterized.\nhttps://creativecommons.org/licenses/by/4.0/\nInter — SIL Open Font License 1.1.").setPositiveButton("Close",null).show();}
    class Dial extends View {
        int value;float lastY,lastAngle;long lastMoveAt,lastSent,lastTapAt;float lastTapX,lastTapY;
        boolean fine,resetGesture;final String id,mode;final long createdGen=gen;final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        final float sensitivity,fineSensitivity,coarseSensitivity;final int step;final boolean acceleration,haptics,doubleTapReset;
        Dial(String key,JSONObject cfg){
            super(MainActivity.this);id=key;JSONObject c=cfg==null?new JSONObject():cfg;
            mode=c.optString("mode","vertical");sensitivity=(float)Math.max(.1,Math.min(5,c.optDouble("sensitivity",1)));
            fineSensitivity=(float)Math.max(.01,Math.min(1,c.optDouble("fine_sensitivity",.2)));
            coarseSensitivity=(float)Math.max(1,Math.min(8,c.optDouble("coarse_sensitivity",2)));
            step=Math.max(1,Math.min(10,c.optInt("step",1)));acceleration=c.optBoolean("acceleration",true);
            haptics=c.optBoolean("haptics",true);doubleTapReset=c.optBoolean("double_tap_reset",false);
            value=controlValues.containsKey(id)?controlValues.get(id):50;setFocusable(true);setClickable(true);
            setContentDescription("Adjustable volume dial. Swipe vertically or rotate. Two fingers for fine adjustment.");
        }
        float angle(float x,float y){return (float)Math.atan2(y-getHeight()/2f,x-getWidth()/2f);}
        int snap(double raw){return Math.max(0,Math.min(100,(int)Math.round(Math.round(raw/step)*step)));}
        void emit(boolean force){
            long now=SystemClock.elapsedRealtime();if(!force&&now-lastSent<75)return;lastSent=now;sentAt.put(id,now);
            send("/action",obj("id",id,"value",value));
        }
        @Override protected void onDraw(Canvas c){
            super.onDraw(c);float x=getWidth()/2f,y=getHeight()/2f,r=Math.min(x,y)-dp(5);if(r<4)return;
            p.setShader(null);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(dp(3));p.setStrokeCap(Paint.Cap.ROUND);
            p.setColor(EDGE);RectF box=new RectF(x-r,y-r,x+r,y+r);c.drawArc(box,135,270,false,p);
            p.setColor(ACCENT);c.drawArc(box,135,270*value/100f,false,p);p.setStyle(Paint.Style.FILL);
            float inner=r-dp(6);p.setShader(new LinearGradient(x-inner,y-inner,x+inner,y+inner,new int[]{0xff46484f,0xff101114,0xff303238},null,Shader.TileMode.CLAMP));
            c.drawCircle(x,y,inner,p);p.setShader(null);p.setColor(INK);p.setTypeface(semi);p.setTextSize(dp(12));p.setTextAlign(Paint.Align.CENTER);
            c.drawText(value+"%",x,y+dp(4),p);p.setTextSize(dp(8));p.setColor(MUTED);c.drawText(mode.equals("rotary")?"ROTATE":"DRAG",x,y+dp(22),p);
        }
        @Override public boolean onTouchEvent(MotionEvent e){
            if(createdGen!=gen)return true;int action=e.getActionMasked();long now=SystemClock.elapsedRealtime();
            if(action==MotionEvent.ACTION_DOWN){
                resetGesture=false;
                if(doubleTapReset&&lastTapAt>0&&now-lastTapAt<android.view.ViewConfiguration.getDoubleTapTimeout()
                    &&Math.hypot(e.getX()-lastTapX,e.getY()-lastTapY)<dp(28)){
                    value=50;controlValues.put(id,value);lastTapAt=0;resetGesture=true;invalidate();emit(true);
                    performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
                }else{
                    lastY=e.getY();lastAngle=angle(e.getX(),e.getY());lastMoveAt=now;fine=false;
                    editing.add(id);if(getParent()!=null)getParent().requestDisallowInterceptTouchEvent(true);
                }
                return true;
            }
            if(resetGesture){if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL){resetGesture=false;performClick();}return true;}
            if(action==MotionEvent.ACTION_POINTER_DOWN){fine=true;lastY=e.getY(0);lastAngle=angle(e.getX(0),e.getY(0));lastMoveAt=now;return true;}
            if(action==MotionEvent.ACTION_MOVE){
                float modifier=fine?fineSensitivity:coarseSensitivity;double delta;
                if(mode.equals("rotary")){
                    float current=angle(e.getX(0),e.getY(0)),d=current-lastAngle;
                    if(d>(float)Math.PI)d-=2f*(float)Math.PI;else if(d<-(float)Math.PI)d+=2f*(float)Math.PI;
                    delta=d/(float)(Math.PI*1.5)*100.0*sensitivity*modifier;lastAngle=current;
                }else{
                    float dy=(lastY-e.getY(0))/getResources().getDisplayMetrics().density;
                    float dt=Math.max(1,now-lastMoveAt);float speed=Math.abs(dy)/dt;
                    float accel=acceleration?1f+Math.min(2.5f,speed/2.2f):1f;
                    delta=dy*sensitivity*modifier*accel;lastY=e.getY(0);
                }
                lastMoveAt=now;int next=snap(value+delta);
                if(next!=value){value=next;controlValues.put(id,value);invalidate();if(haptics)performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);emit(false);}
                return true;
            }
            if(action==MotionEvent.ACTION_POINTER_UP){fine=e.getPointerCount()>2;lastY=e.getY(0);lastAngle=angle(e.getX(0),e.getY(0));lastMoveAt=now;return true;}
            if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL){
                if(getParent()!=null)getParent().requestDisallowInterceptTouchEvent(false);editing.remove(id);
                if(action==MotionEvent.ACTION_UP){emit(true);lastTapAt=now;lastTapX=e.getX();lastTapY=e.getY();performClick();}
                return true;
            }
            return true;
        }
        @Override public boolean onKeyDown(int keyCode,KeyEvent event){
            if(keyCode==KeyEvent.KEYCODE_DPAD_UP||keyCode==KeyEvent.KEYCODE_PLUS||keyCode==KeyEvent.KEYCODE_VOLUME_UP){value=snap(value+step);controlValues.put(id,value);invalidate();emit(true);return true;}
            if(keyCode==KeyEvent.KEYCODE_DPAD_DOWN||keyCode==KeyEvent.KEYCODE_MINUS||keyCode==KeyEvent.KEYCODE_VOLUME_DOWN){value=snap(value-step);controlValues.put(id,value);invalidate();emit(true);return true;}
            return super.onKeyDown(keyCode,event);
        }
        @Override public boolean performClick(){super.performClick();return true;}
    }
    class TouchSurface extends View {
        final String id;final long createdGen=gen;final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        final float sensitivity,scrollSensitivity;final boolean tapToClick,longPressRight,twoFingerScroll,threeFingerSwipe,haptics;
        float startX,startY,lastX,lastY,startCX,startCY,lastCX,lastCY,pendingX,pendingY;long downAt,lastMoveAt;
        int initialPointers=1;boolean moved,longPressed,scrollMode;
        final Runnable longPressTask;
        TouchSurface(String key,JSONObject cfg){
            super(MainActivity.this);id=key;JSONObject c=cfg==null?new JSONObject():cfg;
            sensitivity=(float)Math.max(.25,Math.min(5,c.optDouble("sensitivity",1.35)));
            scrollSensitivity=(float)Math.max(.25,Math.min(4,c.optDouble("scroll_sensitivity",1)));
            tapToClick=c.optBoolean("tap_to_click",true);longPressRight=c.optBoolean("long_press_right",true);
            twoFingerScroll=c.optBoolean("two_finger_scroll",true);threeFingerSwipe=c.optBoolean("three_finger_page_swipe",true);
            haptics=c.optBoolean("haptics",true);
            longPressTask=()->{if(createdGen==gen&&!moved&&!longPressed&&longPressRight){longPressed=true;send("/pointer",obj("op","right"));if(haptics)performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);}};
            setContentDescription("Touch surface. One finger moves pointer, tap clicks, long press right-clicks, two fingers scroll.");
            setMinimumHeight(dp(62));setFocusable(true);
        }
        float centerX(MotionEvent e){float n=0;for(int i=0;i<e.getPointerCount();i++)n+=e.getX(i);return n/Math.max(1,e.getPointerCount());}
        float centerY(MotionEvent e){float n=0;for(int i=0;i<e.getPointerCount();i++)n+=e.getY(i);return n/Math.max(1,e.getPointerCount());}
        void disallow(boolean yes){if(getParent()!=null)getParent().requestDisallowInterceptTouchEvent(yes);}
        void clearGesture(){removeCallbacks(longPressTask);editing.remove(id);disallow(false);}
        @Override protected void onDraw(Canvas c){
            super.onDraw(c);float w=getWidth(),h=getHeight();paint.setStyle(Paint.Style.FILL);paint.setColor(0xff202329);
            c.drawRoundRect(dp(3),dp(3),w-dp(3),h-dp(3),dp(9),dp(9),paint);
            paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(dp(1));paint.setColor(EDGE);c.drawRoundRect(dp(3),dp(3),w-dp(3),h-dp(3),dp(9),dp(9),paint);
            paint.setStyle(Paint.Style.FILL);paint.setColor(ACCENT);paint.setTextAlign(Paint.Align.CENTER);paint.setTypeface(semi);paint.setTextSize(dp(11));
            c.drawText("TOUCH SURFACE",w/2f,h/2f-dp(5),paint);paint.setColor(MUTED);paint.setTypeface(regular);paint.setTextSize(dp(9));
            c.drawText("1 finger move / tap click     ?     2 fingers scroll / tap right-click",w/2f,h/2f+dp(12),paint);
        }
        @Override public boolean onTouchEvent(MotionEvent e){
            if(createdGen!=gen)return true;int a=e.getActionMasked();long now=SystemClock.elapsedRealtime();
            if(a==MotionEvent.ACTION_DOWN){
                startX=lastX=e.getX();startY=lastY=e.getY();startCX=lastCX=startX;startCY=lastCY=startY;
                downAt=now;lastMoveAt=now;pendingX=pendingY=0;initialPointers=1;moved=false;longPressed=false;scrollMode=false;
                editing.add(id);disallow(true);if(longPressRight)postDelayed(longPressTask,android.view.ViewConfiguration.getLongPressTimeout());
                return true;
            }
            if(a==MotionEvent.ACTION_POINTER_DOWN){
                initialPointers=e.getPointerCount();removeCallbacks(longPressTask);startCX=lastCX=centerX(e);startCY=lastCY=centerY(e);
                if(initialPointers>=2&&twoFingerScroll)scrollMode=true;return true;
            }
            if(a==MotionEvent.ACTION_MOVE){
                if(e.getPointerCount()>=3&&threeFingerSwipe){
                    moved=true;removeCallbacks(longPressTask);lastCX=centerX(e);lastCY=centerY(e);return true;
                }
                if(e.getPointerCount()>=2&&twoFingerScroll){
                    moved=true;scrollMode=true;removeCallbacks(longPressTask);float cx=centerX(e),cy=centerY(e);
                    int sx=Math.round((lastCX-cx)*3f*scrollSensitivity),sy=Math.round((lastCY-cy)*3f*scrollSensitivity);
                    if(sx!=0||sy!=0)send("/pointer",obj("op","scroll","dx",sx,"dy",sy));
                    lastCX=cx;lastCY=cy;return true;
                }
                if(e.getPointerCount()==1){
                    float x=e.getX(),y=e.getY(),dx=x-lastX,dy=y-lastY;
                    if(Math.hypot(x-startX,y-startY)>android.view.ViewConfiguration.get(MainActivity.this).getScaledTouchSlop()){
                        moved=true;removeCallbacks(longPressTask);
                    }
                    if(moved&&!longPressed&&!scrollMode){
                        float dt=Math.max(1,now-lastMoveAt),speed=(Math.abs(dx)+Math.abs(dy))/dt;
                        float accel=1f+Math.min(2f,speed/2.5f);pendingX+=dx*sensitivity*accel;pendingY+=dy*sensitivity*accel;
                        if(now-lastMoveAt>=22||Math.abs(pendingX)+Math.abs(pendingY)>=8){
                            int mx=Math.max(-250,Math.min(250,Math.round(pendingX))),my=Math.max(-250,Math.min(250,Math.round(pendingY)));
                            if(mx!=0||my!=0)send("/pointer",obj("op","move","dx",mx,"dy",my));
                            pendingX-=mx;pendingY-=my;lastMoveAt=now;
                        }
                    }
                    lastX=x;lastY=y;return true;
                }
                return true;
            }
            if(a==MotionEvent.ACTION_UP){
                removeCallbacks(longPressTask);
                if(initialPointers>=3&&threeFingerSwipe&&moved&&Math.abs(lastCX-startCX)>dp(65)&&Math.abs(lastCX-startCX)>1.4f*Math.abs(lastCY-startCY)){
                    navigatePage(lastCX<startCX?1:-1);
                }else if(!moved&&!longPressed){
                    if(initialPointers==2)send("/pointer",obj("op","right"));
                    else if(initialPointers==1&&tapToClick)send("/pointer",obj("op","left"));
                    if(haptics)performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
                }
                clearGesture();return true;
            }
            if(a==MotionEvent.ACTION_CANCEL){clearGesture();return true;}
            if(a==MotionEvent.ACTION_POINTER_UP){return true;}
            return true;
        }
    }
    int dynamicColor(String level){
        if("critical".equals(level))return 0xffef6b73;
        if("warning".equals(level))return 0xfff1a85d;
        if("normal".equals(level))return 0xff77cba0;
        return MUTED;
    }
    String statusLabel(String state){
        String s=state==null?"unknown":state.toLowerCase(Locale.ROOT);
        if(s.equals("online"))return "ONLINE";if(s.equals("local"))return "LOCAL ONLY";if(s.equals("offline"))return "OFFLINE";
        if(s.equals("ready"))return "READY";if(s.equals("warming_up"))return "WARMING UP";if(s.equals("degraded"))return "DEGRADED";
        if(s.equals("available")||s.equals("aggregate"))return "AVAILABLE";if(s.equals("unavailable"))return "UNAVAILABLE";if(s.equals("detecting"))return "DETECTING";
        return s.replace('_',' ').toUpperCase(Locale.ROOT);
    }
    String statusLevel(String state){
        String s=state==null?"":state.toLowerCase(Locale.ROOT);
        if(Arrays.asList("online","ready","available").contains(s))return "normal";
        if(Arrays.asList("local","aggregate","warming_up","detecting","degraded").contains(s))return "warning";
        if(Arrays.asList("offline","unavailable","denied","error").contains(s))return "critical";
        return "unknown";
    }
    String dynamicUnit(String metric,String configured){
        if(configured!=null&&!configured.isEmpty())return configured;
        if(metric.endsWith("_bps"))return "MB/s";
        if(metric.equals("cpu")||metric.equals("ram")||metric.equals("gpu")||metric.equals("disk"))return "%";
        if(metric.equals("cpu_freq_mhz"))return "MHz";
        if(metric.endsWith("_gb"))return "GB";
        if(metric.endsWith("_mb"))return "MB";
        if(metric.equals("gpu_temp_c"))return "?C";
        if(metric.equals("network_latency_ms"))return "ms";
        if(metric.equals("process_count"))return "proc";
        return "";
    }
    String dynamicNumber(String metric,double raw,int precision){
        if(Double.isNaN(raw)||Double.isInfinite(raw))return "?";
        if(metric.equals("uptime_s")){
            long seconds=Math.max(0,(long)raw),days=seconds/86400;seconds%=86400;
            long hours=seconds/3600;seconds%=3600;long minutes=seconds/60;seconds%=60;
            return (days>0?days+"d ":"")+String.format(Locale.US,"%02d:%02d:%02d",hours,minutes,seconds);
        }
        if(metric.endsWith("_bps"))raw/=1048576.0;
        return String.format(Locale.US,"%."+Math.max(0,Math.min(2,precision))+"f",raw);
    }
    class DynamicGauge extends View{
        double value,min,max,warning,critical;int precision=1;String metricKey="",unitText="";final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        DynamicGauge(){super(MainActivity.this);}
        void update(double v,double lo,double hi,double warn,double crit,int places){value=v;min=lo;max=hi;warning=warn;critical=crit;precision=places;invalidate();}
        protected void onDraw(Canvas c){
            super.onDraw(c);float cx=getWidth()/2f,cy=getHeight()/2f,r=Math.max(2,Math.min(cx,cy)-dp(7));
            RectF oval=new RectF(cx-r,cy-r,cx+r,cy+r);paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(dp(5));paint.setStrokeCap(Paint.Cap.ROUND);paint.setColor(EDGE);c.drawArc(oval,135,270,false,paint);
            float ratio=Double.isNaN(value)?0:(float)Math.max(0,Math.min(1,(value-min)/Math.max(.0001,max-min)));
            paint.setColor(dynamicColor(value>=critical?"critical":value>=warning?"warning":"normal"));c.drawArc(oval,135,270*ratio,false,paint);
            paint.setStyle(Paint.Style.FILL);paint.setColor(INK);paint.setTypeface(bold);paint.setTextSize(dp(14));paint.setTextAlign(Paint.Align.CENTER);
            c.drawText(Double.isNaN(value)?"?":dynamicNumber(metricKey,value,precision)+(unitText.isEmpty()?"":" "+unitText),cx,cy+dp(5),paint);
        }
    }
    class DynamicSparkline extends View{
        ArrayList<Float> values=new ArrayList<>();double min,max;final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        DynamicSparkline(){super(MainActivity.this);}
        void update(ArrayDeque<Float> source,double lo,double hi,int limit){
            values.clear();if(source!=null){int skip=Math.max(0,source.size()-limit),i=0;for(Float v:source)if(i++>=skip)values.add(v);}
            min=lo;max=hi;invalidate();
        }
        protected void onDraw(Canvas c){
            super.onDraw(c);float left=dp(5),right=getWidth()-dp(5),top=dp(7),bottom=getHeight()-dp(7);
            paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(dp(1));paint.setColor(EDGE);c.drawLine(left,bottom,right,bottom,paint);
            if(values.size()<2)return;double span=Math.max(.0001,max-min);Path path=new Path();
            for(int i=0;i<values.size();i++){float x=left+(right-left)*i/(float)(values.size()-1);float y=bottom-(float)Math.max(0,Math.min(1,(values.get(i)-min)/span))*(bottom-top);if(i==0)path.moveTo(x,y);else path.lineTo(x,y);}
            paint.setColor(ACCENT);paint.setStrokeWidth(dp(2));c.drawPath(path,paint);
        }
    }
    class DynamicWidgetView extends LinearLayout{
        final String id,type,metric,labelText,unit,template,timeFormat;
        final long refreshMs;final int precision,historyLimit;
        final double min,max,warning,critical;
        TextView valueText;ProgressBar progress;DynamicGauge gauge;DynamicSparkline sparkline;long lastUpdate;
        DynamicWidgetView(String key,String label,JSONObject cfg){
            super(MainActivity.this);id=key;labelText=label;JSONObject c=cfg==null?new JSONObject():cfg;
            type=c.optString("type","metric");metric=c.optString("metric","cpu");
            refreshMs=Math.max(500,c.optLong("refresh_ms",1000));precision=Math.max(0,Math.min(2,c.optInt("precision",1)));
            historyLimit=Math.max(5,Math.min(120,c.optInt("history",60)));
            min=c.optDouble("min",0);max=Math.max(min+.0001,c.optDouble("max",100));
            warning=c.has("warning")?c.optDouble("warning",Double.POSITIVE_INFINITY):Double.POSITIVE_INFINITY;
            critical=c.has("critical")?c.optDouble("critical",Double.POSITIVE_INFINITY):Double.POSITIVE_INFINITY;
            unit=dynamicUnit(metric,c.optString("unit",""));template=c.optString("template","{value} {unit}");timeFormat=c.optString("time_format","24h");
            setOrientation(VERTICAL);setGravity(Gravity.CENTER);setPadding(dp(2),dp(2),dp(2),dp(2));
            if(type.equals("gauge")){
                gauge=new DynamicGauge();gauge.metricKey=metric;gauge.unitText=unit;addView(gauge,new LinearLayout.LayoutParams(-1,0,1));
            }else{
                valueText=text("?",type.equals("metric")?23:19,INK);valueText.setTypeface(bold);valueText.setGravity(Gravity.CENTER);
                valueText.setMaxLines(2);valueText.setTextSize(type.equals("clock")?25:type.equals("status")?17:20);
                addView(valueText,new LinearLayout.LayoutParams(-1,0,1));
                if(type.equals("progress")){
                    progress=new ProgressBar(MainActivity.this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(1000);
                    progress.setProgressTintList(android.content.res.ColorStateList.valueOf(ACCENT));addView(progress,new LinearLayout.LayoutParams(-1,dp(9)));
                }else if(type.equals("sparkline")){
                    sparkline=new DynamicSparkline();addView(sparkline,new LinearLayout.LayoutParams(-1,dp(38)));
                }
            }
        }
        void updateClock(){
            if(!type.equals("clock")||valueText==null)return;
            String pattern=timeFormat.equals("12h")?"hh:mm:ss a":"HH:mm:ss";
            valueText.setText(new java.text.SimpleDateFormat(pattern,Locale.getDefault()).format(new java.util.Date()));
        }
        void update(JSONObject data,ArrayDeque<Float> samples){
            if(type.equals("clock")){updateClock();return;}
            long now=SystemClock.elapsedRealtime();if(lastUpdate!=0&&now-lastUpdate<refreshMs)return;lastUpdate=now;
            if(data==null)data=new JSONObject();
            if(type.equals("status")||metric.equals("network_state")||metric.equals("gpu_status")||metric.equals("status")){
                String state=data.optString(metric,"unknown"),shown=statusLabel(state);
                if(type.equals("text"))shown=template.replace("{value}",shown).replace("{unit}","").replace("{label}",labelText).replace("{status}",shown);
                if(valueText!=null){valueText.setText(shown);valueText.setTextColor(dynamicColor(statusLevel(state)));}
                return;
            }
            double raw=data.optDouble(metric,Double.NaN);
            if(Double.isNaN(raw)||Double.isInfinite(raw)){
                if(valueText!=null){valueText.setText("?");valueText.setTextColor(MUTED);}
                if(progress!=null)progress.setProgress(0);
                if(gauge!=null)gauge.update(Double.NaN,min,max,warning,critical,precision);
                if(sparkline!=null)sparkline.update(samples,min,max,historyLimit);
                return;
            }
            String number=dynamicNumber(metric,raw,precision),shown=number+(unit.isEmpty()?"":" "+unit);
            if(type.equals("text"))shown=template.replace("{value}",number).replace("{unit}",unit).replace("{label}",labelText).replace("{status}",number);
            String level=raw>=critical?"critical":raw>=warning?"warning":"normal";
            if(valueText!=null){valueText.setText(shown);valueText.setTextColor(dynamicColor(level));}
            if(progress!=null){
                float ratio=(float)Math.max(0,Math.min(1,(raw-min)/(max-min)));
                progress.setProgress((int)(ratio*1000));progress.setProgressTintList(android.content.res.ColorStateList.valueOf(dynamicColor(level)));
            }
            if(gauge!=null)gauge.update(raw,min,max,warning,critical,precision);
            if(sparkline!=null)sparkline.update(samples,min,max,historyLimit);
        }
    }
    void syncDynamicWidgets(){
        HashSet<String> sampled=new HashSet<>();
        for(DynamicWidgetView v:dynamicViews.values()){
            if(v.type.equals("clock")||v.metric.isEmpty()||sampled.contains(v.metric))continue;
            Object raw=monitor.opt(v.metric);
            if(raw instanceof Number){
                double n=((Number)raw).doubleValue();
                if(!Double.isNaN(n)&&!Double.isInfinite(n)){
                    ArrayDeque<Float> h=dynamicHistory.get(v.metric);if(h==null){h=new ArrayDeque<>();dynamicHistory.put(v.metric,h);}
                    h.addLast((float)n);while(h.size()>120)h.removeFirst();sampled.add(v.metric);
                }
            }
        }
        for(DynamicWidgetView v:dynamicViews.values())v.update(monitor,dynamicHistory.get(v.metric));
    }
    LinearLayout root,tabs,pageTabs,deck;HorizontalScrollView pageStrip;TextView status,metrics,alertsButton;
    JSONArray pages=new JSONArray();int page=0;String currentPageId="",revision="",active="",pc="PC";
    volatile Net net;volatile SSLSocket socket;volatile long gen=0;volatile boolean ready=false,closed=false;
    final ExecutorService worker=Executors.newSingleThreadExecutor();final ExecutorService events=Executors.newSingleThreadExecutor();
    final Handler ui=new Handler(Looper.getMainLooper());final Map<String,TextView> gauges=new HashMap<>();
    final Runnable dynamicClockTick=new Runnable(){public void run(){
        boolean active=false;for(DynamicWidgetView v:dynamicViews.values())if(v.type.equals("clock")){v.updateClock();active=true;}
        if(active&&!closed)ui.postDelayed(this,1000);
    }};
    JSONObject monitor=new JSONObject();JSONObject obsState=new JSONObject(),bridgeStates=new JSONObject(),truckState=new JSONObject();JSONArray integrationControl=null;long obsUpdated=0;
    int dp(float x){return (int)(getResources().getDisplayMetrics().density*x+.5f);}
    GradientDrawable bg(int c,int r){GradientDrawable d=new GradientDrawable();d.setColor(c);d.setCornerRadius(dp(r));return d;}
    TextView text(String s,int size,int c){TextView t=new TextView(this);t.setText(s);t.setTextSize(size);t.setTextColor(c);t.setTypeface(regular);return t;}
    LinearLayout vertical(){LinearLayout l=new LinearLayout(this);l.setOrientation(1);return l;}
    LinearLayout horizontal(){LinearLayout l=new LinearLayout(this);l.setOrientation(0);l.setGravity(Gravity.CENTER_VERTICAL);return l;}
    TextView pill(String s,Runnable action){TextView t=text(s,13,INK);t.setGravity(Gravity.CENTER);t.setPadding(dp(12),dp(12),dp(12),dp(12));t.setBackground(outline(PANEL,EDGE,9));t.setTypeface(semi);t.setOnClickListener(v->action.run());return t;}
    void add(LinearLayout l,View v){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-2,-2);p.setMargins(dp(3),dp(3),dp(3),dp(3));l.addView(v,p);}
    @Override public void onCreate(Bundle b){super.onCreate(b);smart=new SmartDesk(this);productivity=new Productivity(this);intelligent=new IntelligentDeck(this);regular=Typeface.createFromAsset(getAssets(),"fonts/Inter-Regular.ttf");semi=Typeface.createFromAsset(getAssets(),"fonts/Inter-SemiBold.ttf");bold=Typeface.createFromAsset(getAssets(),"fonts/Inter-Bold.ttf");getWindow().setStatusBarColor(BG);getWindow().setNavigationBarColor(BG);getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);makeUI();
        vault=new DeviceVault(getPreferences(0));try{JSONObject q=vault.selected();if(q!=null)connect(fromRecord(q));else setup();}
        catch(Exception e){status("Secure storage unavailable — existing credentials retained",false);setup();}networkMonitor();}
    void headerAction(LinearLayout row,String title,String icon,Runnable run){
        TextView b=pill(title,run);b.setTextSize(12);b.setPadding(dp(4),dp(5),dp(4),dp(5));b.setMinHeight(dp(48));b.setSingleLine(true);b.setEllipsize(android.text.TextUtils.TruncateAt.END);
        Bitmap img=basil(icon);if(img!=null){android.graphics.drawable.BitmapDrawable d=new android.graphics.drawable.BitmapDrawable(getResources(),img);d.setBounds(0,0,dp(17),dp(17));b.setCompoundDrawables(null,d,null,null);b.setCompoundDrawablePadding(dp(3));}
        b.setContentDescription(title);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(dp(3),dp(3),dp(3),dp(3));row.addView(b,lp);
    }
    void makeUI(){
        root=vertical();root.setBackgroundColor(BG);root.setPadding(dp(12),dp(10),dp(12),dp(10));
        root.setOnApplyWindowInsetsListener((v,i)->{v.setPadding(dp(12)+i.getSystemWindowInsetLeft(),dp(10)+i.getSystemWindowInsetTop(),dp(12)+i.getSystemWindowInsetRight(),dp(10)+i.getSystemWindowInsetBottom());return i.consumeSystemWindowInsets();});
        // Brand and actions occupy independent rows: never squeeze the title into the remaining pixels.
        LinearLayout head=vertical();LinearLayout brand=horizontal();brand.setGravity(Gravity.CENTER_VERTICAL);
        ImageView mark=new ImageView(this);mark.setImageResource(getResources().getIdentifier("tactevio","drawable",getPackageName()));mark.setLayoutParams(new LinearLayout.LayoutParams(dp(38),dp(38)));mark.setPadding(0,0,dp(5),0);add(brand,mark);LinearLayout name=vertical();
        TextView t=text("TACTEVIO",20,INK);t.setTypeface(bold);t.setSingleLine(true);t.setEllipsize(android.text.TextUtils.TruncateAt.END);name.addView(t);
        TextView sub=text("MOBILE / CONTROL DECK",10,ACCENT);sub.setSingleLine(true);sub.setEllipsize(android.text.TextUtils.TruncateAt.END);name.addView(sub);brand.addView(name,new LinearLayout.LayoutParams(0,-2,1));head.addView(brand);
        LinearLayout toolbar=horizontal();toolbar.setGravity(Gravity.CENTER_VERTICAL);
        headerAction(toolbar,"Devices","desktop-outline",()->choosePC());
        headerAction(toolbar,"Display","desktop-outline",()->openDisplay());
        headerAction(toolbar,"Tools","settings-adjust-outline",()->tools());
        headerAction(toolbar,"Alerts","bell-outline",()->intelligent.show());alertsButton=(TextView)toolbar.getChildAt(toolbar.getChildCount()-1);
        head.addView(toolbar,new LinearLayout.LayoutParams(-1,-2));root.addView(head,new LinearLayout.LayoutParams(-1,-2));
        LinearLayout info=vertical();info.setPadding(dp(12),dp(9),dp(12),dp(9));info.setBackground(outline(PANEL,EDGE,10));LinearLayout.LayoutParams ip=new LinearLayout.LayoutParams(-1,-2);ip.setMargins(0,dp(12),0,dp(9));root.addView(info,ip);
        status=text("Not connected",12,MUTED);status.setTypeface(semi);info.addView(status);metrics=text("CPU —   RAM —   GPU —",12,ACCENT);metrics.setPadding(0,dp(5),0,0);info.addView(metrics);
        HorizontalScrollView strip=new HorizontalScrollView(this);strip.setHorizontalScrollBarEnabled(false);tabs=horizontal();strip.addView(tabs);strip.setOnTouchListener(new View.OnTouchListener(){float x;public boolean onTouch(View v,MotionEvent e){if(e.getAction()==0)x=e.getX();if(e.getAction()==1&&Math.abs(e.getX()-x)>dp(70)&&pages.length()>1){page=(page+(e.getX()<x?1:pages.length()-1))%pages.length();currentPageId=rootPageId(pages.optJSONObject(page));render();return true;}return false;}});root.addView(strip,new LinearLayout.LayoutParams(-1,-2));
        pageStrip=new HorizontalScrollView(this);pageStrip.setHorizontalScrollBarEnabled(false);pageTabs=horizontal();pageStrip.addView(pageTabs);root.addView(pageStrip,new LinearLayout.LayoutParams(-1,-2));
        ScrollView scroll=new ScrollView(this);scroll.setClipToPadding(false);deck=vertical();deck.setPadding(0,dp(7),0,dp(7));scroll.addView(deck);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));TextView foot=text("SECURE LOCAL NETWORK   /   V4.0.2",10,MUTED);foot.setGravity(Gravity.CENTER);foot.setPadding(0,dp(5),0,dp(3));foot.setOnClickListener(v->credits());root.addView(foot);setContentView(root);render();
    }
    void status(String s,boolean good){status.setText(s);status.setTextColor(good?0xff70e0ad:MUTED);}
    void setup(){
        LinearLayout l=vertical();l.setPadding(dp(18),dp(8),dp(18),dp(8));
        l.addView(text("On PC: Start → Pair / QR (LAN), or Operations → USB Connection → Pair USB. Scan or paste the link.",14,INK));
        EditText link=new EditText(this);link.setHint("streamdesk://PC:8765/pin/code");link.setTextSize(12);l.addView(link);
        l.addView(iconPill("Scan camera","camera-outline",()->cameraScan()));
        l.addView(iconPill("Import QR image","image-outline",()->{Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("image/*");i.addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(i,42);}));
        l.addView(iconPill("Find PCs on Wi-Fi","hotspot-outline",()->discover()));
        AlertDialog d=new AlertDialog.Builder(this).setTitle("Secure pairing").setView(l).setNegativeButton("Cancel",null).setPositiveButton("Pair",null).create();
        d.setOnShowListener(x->d.getButton(-1).setOnClickListener(v->{String value=link.getText().toString().trim();if(!value.startsWith("streamdesk://")){link.setError("Use link shown by PC");return;}d.dismiss();pair(value);}));d.show();
    }
    void cameraScan(){
        if(checkSelfPermission(android.Manifest.permission.CAMERA)!=android.content.pm.PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{android.Manifest.permission.CAMERA},43);return;}
        LinearLayout l=vertical();l.addView(text("Point camera at the QR displayed on your own PC.",13,INK));SurfaceView preview=new SurfaceView(this);l.addView(preview,new LinearLayout.LayoutParams(-1,dp(300)));
        AlertDialog d=new AlertDialog.Builder(this).setTitle("Scan pairing QR").setView(l).setNegativeButton("Cancel",null).create();
        final android.hardware.Camera[] cam={null};final boolean[] done={false};final long[] last={0};cameraDialog=d;
        l.addView(iconPill("Flashlight","lightbulb-outline",()->{try{if(cam[0]==null)return;android.hardware.Camera.Parameters q=cam[0].getParameters();java.util.List<String> modes=q.getSupportedFlashModes();if(modes==null||!modes.contains("torch"))return;q.setFlashMode("torch".equals(q.getFlashMode())?"off":"torch");cam[0].setParameters(q);}catch(Exception ignored){}}));
        Runnable release=()->{if(cam[0]!=null){try{cam[0].setPreviewCallback(null);cam[0].stopPreview();}catch(Exception ignored){}cam[0].release();cam[0]=null;}};
        preview.getHolder().addCallback(new SurfaceHolder.Callback(){public void surfaceCreated(SurfaceHolder h){try{cam[0]=android.hardware.Camera.open();android.hardware.Camera.CameraInfo info=new android.hardware.Camera.CameraInfo();android.hardware.Camera.getCameraInfo(0,info);int rot=getWindowManager().getDefaultDisplay().getRotation();int degrees=rot==1?90:rot==2?180:rot==3?270:0;cam[0].setDisplayOrientation((info.orientation-degrees+360)%360);android.hardware.Camera.Parameters p=cam[0].getParameters();if(p.getSupportedFocusModes()!=null&&p.getSupportedFocusModes().contains(android.hardware.Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))p.setFocusMode(android.hardware.Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);p.setPreviewFormat(android.graphics.ImageFormat.NV21);cam[0].setParameters(p);cam[0].setPreviewDisplay(h);
            cam[0].setPreviewCallback((bytes,c)->{if(done[0]||SystemClock.elapsedRealtime()-last[0]<350)return;last[0]=SystemClock.elapsedRealtime();try{android.hardware.Camera.Size sz=c.getParameters().getPreviewSize();PlanarYUVLuminanceSource src=new PlanarYUVLuminanceSource(bytes,sz.width,sz.height,0,0,sz.width,sz.height,false);String value=new MultiFormatReader().decode(new BinaryBitmap(new HybridBinarizer(src))).getText();if(value.startsWith("streamdesk://")){done[0]=true;ui.post(()->{d.dismiss();new AlertDialog.Builder(MainActivity.this).setTitle("Pair with this QR?").setMessage("Only approve QR codes from your own PC.").setNegativeButton("Cancel",null).setPositiveButton("Pair",(q,i)->pair(value)).show();});}}catch(Exception ignored){}});
            cam[0].startPreview();}catch(Exception e){release.run();status("Camera unavailable",false);d.dismiss();}}
            public void surfaceChanged(SurfaceHolder h,int fmt,int w,int ht){}public void surfaceDestroyed(SurfaceHolder h){release.run();}});
        d.setOnDismissListener(x->{release.run();cameraDialog=null;});d.show();
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] g){super.onRequestPermissionsResult(r,p,g);if(r==43&&g.length>0&&g[0]==android.content.pm.PackageManager.PERMISSION_GRANTED)cameraScan();}
    void discover(){status("Searching local network…",false);worker.execute(()->{try{List<DiscoveryManager.Endpoint> pcs=DiscoveryManager.scan(this);ui.post(()->new AlertDialog.Builder(this).setTitle("Discovered PCs (unverified)").setMessage(pcs.isEmpty()?"No PC found. Check private firewall, Wi-Fi isolation or enter QR link.":android.text.TextUtils.join("\\n",pcs)+"\\n\\nUse the pairing QR from your selected PC. Discovery is not proof of identity.").setPositiveButton("OK",null).show());}catch(Exception e){ui.post(()->status("Discovery failed",false));}});}
    @Override protected void onActivityResult(int req,int result,Intent data){super.onActivityResult(req,result,data);if(req!=42||result!=RESULT_OK||data==null)return;worker.execute(()->{try{
        BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;try(InputStream in=getContentResolver().openInputStream(data.getData())){BitmapFactory.decodeStream(in,null,o);}o.inSampleSize=1;while(Math.max(o.outWidth,o.outHeight)/o.inSampleSize>1600)o.inSampleSize*=2;o.inJustDecodeBounds=false;
        Bitmap b;try(InputStream in=getContentResolver().openInputStream(data.getData())){b=BitmapFactory.decodeStream(in,null,o);}if(b==null)throw new IOException();int w=b.getWidth(),h=b.getHeight();int[] pixels=new int[w*h];b.getPixels(pixels,0,w,0,0,w,h);b.recycle();
        String value=new MultiFormatReader().decode(new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(w,h,pixels)))).getText();
        ui.post(()->new AlertDialog.Builder(this).setTitle("Pair with this QR?").setMessage("Only approve QR codes from your own PC.").setNegativeButton("Cancel",null).setPositiveButton("Pair",(d,i)->pair(value)).show());
    }catch(Exception e){ui.post(()->status("Could not read QR image",false));}});}
    void pair(String value){
        final String h,pin,code,id;final int port;final boolean modern;
        try{java.net.URI u=new java.net.URI(value.trim());if(!"streamdesk".equals(u.getScheme())||u.getUserInfo()!=null||u.getQuery()!=null||u.getFragment()!=null||value.length()>512)throw new Exception();h=u.getHost();port=u.getPort();if(h==null||!validEndpoint(h,port))throw new Exception();String[] parts=u.getPath().substring(1).split("/");modern=parts.length==4&&parts[0].equals("v3");if(!modern&&(parts.length!=2||"127.0.0.1".equals(h)))throw new Exception();id=modern?java.util.UUID.fromString(parts[1]).toString():"";pin=parts[modern?2:0].toLowerCase(Locale.ROOT);code=parts[modern?3:1].toLowerCase(Locale.ROOT);if(!pin.matches("[0-9a-f]{64}")||!code.matches("[0-9a-f]{32}"))throw new Exception();}
        catch(Exception e){status("Invalid pairing link",false);return;}
        final long g=gen;final java.util.concurrent.atomic.AtomicBoolean cancelled=new java.util.concurrent.atomic.AtomicBoolean(false);
        AlertDialog progress=new AlertDialog.Builder(this).setTitle("Secure pairing").setMessage(modern?"Verify and approve this phone on PC Companion.":"Verifying PC certificate…").setNegativeButton("Cancel",(d,i)->cancelled.set(true)).create();progress.setOnCancelListener(d->cancelled.set(true));progress.show();
        worker.execute(()->{try{Net n=new Net(h,port,pin,"");String token;
            if(modern){String ticket=n.post("/pair/request",obj("code",code,"name",android.os.Build.MODEL,"server_id",id)).getString("ticket");long until=SystemClock.elapsedRealtime()+120000;token=null;
                while(!cancelled.get()&&g==gen&&SystemClock.elapsedRealtime()<until){JSONObject r=n.post("/pair/status",obj("ticket",ticket));String state=r.optString("state");if(state.equals("approved")){token=r.getString("token");break;}if(!state.equals("pending"))throw new IOException("Pairing "+state);Thread.sleep(1000);}
                if(token==null)throw new IOException("Pairing not approved");
            }else token=n.post("/pair",obj("code",code,"name",android.os.Build.MODEL)).getString("token");
            Net verified=new Net(h,port,pin,token);final String finalToken=token;
            ui.post(()->{progress.dismiss();if(cancelled.get()||g!=gen||closed)return;try{vault.put(h,port,pin,finalToken,h,id);connect(verified);}catch(Exception e){status("Secure device storage failed",false);}});
        }catch(Exception e){ui.post(()->{progress.dismiss();if(!cancelled.get())status("Pairing failed: "+(e instanceof Net.HttpFailure?"HTTP "+((Net.HttpFailure)e).status:e.getClass().getSimpleName()),false);});}});
    }
    boolean validIP(String h){String[] p=h.split("\\.");if(p.length!=4)return false;try{int[] x=new int[4];for(int i=0;i<4;i++){x[i]=Integer.parseInt(p[i]);if(x[i]<0||x[i]>255)return false;}return x[0]==10||x[0]==192&&x[1]==168||x[0]==172&&x[1]>=16&&x[1]<=31||x[0]==169&&x[1]==254;}catch(Exception e){return false;}}
    JSONObject obj(Object... a){JSONObject o=new JSONObject();try{for(int i=0;i<a.length;i+=2)o.put(String.valueOf(a[i]),a[i+1]);}catch(Exception e){throw new IllegalArgumentException(e);}return o;}
    void connect(Net n){
        String storedId="";Net alternate=null;try{JSONArray list=vault.read();for(int i=0;i<list.length();i++){JSONObject q=list.getJSONObject(i);if(n.pin.equals(q.optString("pin"))){storedId=q.optString("server_id");if(smart.fallback()&&!storedId.isEmpty()){
                if(n.isUsb()){String h=q.optString("lan_host","");int port=q.optInt("lan_port",8765);if(validIP(h))alternate=new Net(h,port,n.pin,n.token);}
                else if(q.optBoolean("usb_verified")||"127.0.0.1".equals(q.optString("host")))alternate=new Net("127.0.0.1",Net.USB_PORT,n.pin,n.token);
            }}}}catch(Exception ignored){}final String expectedId=storedId;final Net fallbackNet=alternate;
        String priorPin=net==null?"":net.pin;boolean samePC=n.pin.equals(priorPin);String priorPage=currentPageId;int priorWorkspace=page;
        long g=++gen;manualDisconnect=false;clearCommands();if(eventTask!=null)eventTask.cancel(true);closeSocket();net=n;controlValues.clear();samples.clear();dynamicHistory.clear();dynamicViews.clear();monitor=new JSONObject();revision="";active="";if(!samePC||pages.length()==0)pages=loadCache(n.pin);page=samePC?Math.min(priorWorkspace,Math.max(0,pages.length()-1)):0;currentPageId=samePC?priorPage:"";render();
        transition(ConnectionState.CONNECTING,n.isUsb()?"USB / verifying saved PC":"LAN / verifying saved PC");
        eventTask=events.submit(()->{int delay=1000;Net candidate=n;while(!closed&&!suspended&&g==gen&&!Thread.currentThread().isInterrupted()){
            long begun=SystemClock.elapsedRealtime();final Net attempt=candidate;
            ui.post(()->{if(g==gen){clearCommands();transition(ConnectionState.VERIFYING,(attempt.isUsb()?"USB":"LAN")+" / TLS pin");}});
            try{
                // A ping confirms the endpoint and credential before the stream. Legacy /ping remains supported.
                JSONObject hello=candidate.post("/ping",obj(),true);String identity=hello.optString("server_id");if(!expectedId.isEmpty()&&!expectedId.equals(identity)){ui.post(()->{if(g==gen){clearCommands();transition(ConnectionState.TRUST_ERROR,"Saved server ID mismatch");}});return;}
                ui.post(()->{if(g==gen){net=attempt;transition(ConnectionState.SYNCING,"Waiting for full deck");}});
                candidate.events(d->ui.post(()->{if(g==gen&&net==attempt){if(!identity.isEmpty()&&!identity.equals(d.optString("server_id",identity))){stopConnection(true);transition(ConnectionState.TRUST_ERROR,"Server identity changed");return;}apply(d);}}),sock->{if(g!=gen){try{sock.close();}catch(Exception ignored){}}else socket=sock;});
            }catch(Exception e){
                if(g!=gen||suspended||closed||Thread.currentThread().isInterrupted())return;
                if(e instanceof Net.HttpFailure){int c=((Net.HttpFailure)e).status;if(c==401||c==403){ui.post(()->{if(g==gen){clearCommands();transition(c==401?ConnectionState.AUTH_REQUIRED:ConnectionState.PERMISSION_DENIED,c==401?"Pair again":"Check PC permissions");pages=new JSONArray();page=0;currentPageId="";new android.util.AtomicFile(cacheFile(n.pin)).delete();render();}});return;}}
                boolean trust=false;for(Throwable x=e;x!=null;x=x.getCause())if(x instanceof java.security.cert.CertificateException||x instanceof javax.net.ssl.SSLHandshakeException)trust=true;
                if(trust){
                    if(attempt.isUsb()||fallbackNet!=null){ui.post(()->{if(g==gen){clearCommands();transition(ConnectionState.TRUST_ERROR,"Certificate mismatch; transport switching stopped");}});return;}
                    boolean foundVerified=false;try{int tries=0;for(DiscoveryManager.Endpoint ep:DiscoveryManager.scan(this)){if(g!=gen)return;if(!validIP(ep.host)||(ep.host.equals(candidate.host)&&ep.port==candidate.port)||++tries>6)continue;try{Net test=new Net(ep.host,ep.port,n.pin,n.token);JSONObject r=test.post("/ping",obj());if(!expectedId.isEmpty()&&!expectedId.equals(r.optString("server_id")))continue;candidate=test;Net verified=test;ui.post(()->{if(g==gen)try{vault.put(verified.host,verified.port,verified.pin,verified.token,ep.name,r.optString("server_id"));}catch(Exception ignored){}});foundVerified=true;break;}catch(Exception ignored){}}}catch(Exception ignored){}
                    if(foundVerified)continue;
                    ui.post(()->{if(g==gen){clearCommands();transition(ConnectionState.TRUST_ERROR,"Certificate verification failed");}});return;
                }
            }
            if(g!=gen||suspended||closed)return;
            ui.post(()->{if(g==gen){clearCommands();transition(ConnectionState.RECONNECTING,attempt.isUsb()?"USB / reconnect cable":"LAN / no commands replayed");}});
            if(fallbackNet!=null&&smart.fallback()){candidate=attempt==fallbackNet?n:fallbackNet;}else if(!attempt.isUsb()&&delay>=2000)try{int tries=0;for(DiscoveryManager.Endpoint found:DiscoveryManager.scan(this)){
                if(g!=gen||Thread.currentThread().isInterrupted())return;
                if(!validIP(found.host)||(found.host.equals(candidate.host)&&found.port==candidate.port)||++tries>6)continue;
                try{Net test=new Net(found.host,found.port,n.pin,n.token);JSONObject r=test.post("/ping",obj());if(!expectedId.isEmpty()&&!expectedId.equals(r.optString("server_id")))continue;candidate=test;Net verified=test;ui.post(()->{if(g==gen){try{vault.put(verified.host,verified.port,verified.pin,verified.token,found.name,r.optString("server_id"));}catch(Exception ignored){}}});break;}catch(Exception ignored){}
            }}catch(Exception ignored){}
            if(SystemClock.elapsedRealtime()-begun>15000)delay=1000;
            try{Thread.sleep(250+new java.util.Random().nextInt(Math.max(1,delay)));}catch(InterruptedException e){return;}delay=Math.min(30000,delay*2);
        }});
    }
    void closeSocket(){SSLSocket s=socket;socket=null;if(s!=null)try{s.close();}catch(Exception ignored){}}
    void apply(JSONObject d){
        JSONArray p=d.optJSONArray("pages");if(!ready&&p==null)return;
        if(!ready&&net!=null)try{vault.put(net.host,net.port,net.pin,net.token,d.optString("name",net.host),d.optString("server_id"));}catch(Exception ignored){}
        String next=d.optString("session_id");if(!next.equals(sessionId)){commandEpoch++;commands.getQueue().clear();sessionId=next;}
        if(d.has("server_time"))clockOffset=d.optLong("server_time")-System.currentTimeMillis();
        pc=d.optString("name","PC");boolean rebuild=false;
        if(p!=null&&(revision.isEmpty()||!revision.equals(d.optString("revision")))){
            String oldWorkspace=pages.optJSONObject(page)==null?"":pages.optJSONObject(page).optString("id");
            String oldName=pages.optJSONObject(page)==null?"":pages.optJSONObject(page).optString("name");
            pages=p;revision=d.optString("revision");int match=-1;
            for(int i=0;i<pages.length();i++){JSONObject w=pages.optJSONObject(i);if(w!=null&&(!oldWorkspace.isEmpty()&&oldWorkspace.equals(w.optString("id"))||oldWorkspace.isEmpty()&&oldName.equals(w.optString("name")))){match=i;break;}}
            page=match>=0?match:Math.min(page,Math.max(0,pages.length()-1));
            if(findPage(pages.optJSONObject(page),currentPageId)==null)currentPageId=rootPageId(pages.optJSONObject(page));
            rebuild=true;if(net!=null)saveCache(net.pin,p);
        }
        boolean wasReady=ready;ready=true;if(!wasReady||connectionState!=ConnectionState.CONNECTED)transition(ConnectionState.CONNECTED,pc+(net!=null&&net.isUsb()?" / USB":" / LAN"));if(!wasReady)smart.connected();
        active=d.optString("active","");
        JSONObject m=d.optJSONObject("monitor");if(m!=null)monitor=m;
        JSONObject integration=d.optJSONObject("integration");if(integration!=null){JSONObject obs=integration.optJSONObject("obs");if(obs!=null){obsState=obs;obsUpdated=SystemClock.elapsedRealtime();}JSONObject bridges=integration.optJSONObject("bridges");bridgeStates=bridges==null?new JSONObject():bridges;integrationControl=integration.optJSONArray("allowed_control");JSONObject ts=integration.optJSONObject("telemetry");truckState=ts==null?new JSONObject():ts;}else{obsState=new JSONObject();bridgeStates=new JSONObject();truckState=new JSONObject();integrationControl=new JSONArray();obsUpdated=0;}
        if(rebuild)render();syncVolume(monitor);samples.add(new float[]{(float)monitor.optDouble("cpu",-1),(float)monitor.optDouble("ram",-1),(float)monitor.optDouble("gpu",-1),(float)(monitor.optDouble("network_rx_bps",0)*8.0/1000000.0),(float)(monitor.optDouble("network_tx_bps",0)*8.0/1000000.0)});while(samples.size()>120)samples.removeFirst();syncDynamicWidgets();
        metrics.setText("CPU "+metric("cpu")+"   RAM "+metric("ram")+"   GPU "+metric("gpu"));
        for(Map.Entry<String,TextView> entry:gauges.entrySet())entry.getValue().setText(metric(entry.getKey().split(":")[0]));
    }
    String metric(String key){return monitor.isNull(key)?"—":monitor.optString(key,"—")+"%";}
    void send(String route,JSONObject data){
        if(!ready||net==null){status("Offline — command not sent",false);return;}
        Net n=net;long g=gen,epoch=commandEpoch,queued=SystemClock.elapsedRealtime();String sid=sessionId;
        String rid=UUID.randomUUID().toString().replace("-","");
        try{if(!sid.isEmpty()){data.put("request_id",rid);data.put("session_id",sid);data.put("expires_at",System.currentTimeMillis()+clockOffset+5000);}
            commands.execute(()->{if(g!=gen||epoch!=commandEpoch||!ready||n!=net)return;if(SystemClock.elapsedRealtime()-queued>5000){ui.post(()->{if(g==gen)status("Command expired, not sent",false);});return;}
                try{JSONObject r=n.post(route,data);if(!sid.isEmpty()&&!rid.equals(r.optString("request_id")))throw new IOException("ACK mismatch");if(route.equals("/action")||route.equals("/integration/action")||route.equals("/desk/media/action"))ui.post(()->{if(g==gen&&epoch==commandEpoch)status((r.optBoolean("queued",false)?"Queued / ":r.optBoolean("verified",true)?"Done / ":"Dispatched / ")+r.optString("label","Action"),true);});}
                catch(Exception e){ui.post(()->{if(g==gen&&epoch==commandEpoch)status(e instanceof Net.HttpFailure&&((Net.HttpFailure)e).status==409?"Rejected / "+e.getMessage():"Command failed or result unknown — not retried",false);});}
            });
        }catch(Exception e){status("Command queue full or invalid — not sent",false);}
    }
    String rootPageId(JSONObject w){return w==null?"":w.optString("id","root:"+w.optString("name"));}
    String pageId(JSONObject w,JSONObject p){return p==w?rootPageId(w):p==null?"":p.optString("id");}
    JSONArray subpages(JSONObject w){JSONArray a=w==null?null:w.optJSONArray("subpages");return a==null?new JSONArray():a;}
    JSONObject findPage(JSONObject w,String id){
        if(w==null)return null;if(id==null||id.isEmpty()||id.equals(rootPageId(w)))return w;
        JSONArray a=subpages(w);for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null&&id.equals(p.optString("id")))return p;}return null;
    }
    JSONObject folderOwner(JSONObject w,String folderId){
        if(w==null||folderId==null||folderId.isEmpty())return null;
        JSONArray pages=subpages(w);JSONObject[] all=new JSONObject[pages.length()+1];all[0]=w;for(int i=0;i<pages.length();i++)all[i+1]=pages.optJSONObject(i);
        for(JSONObject p:all){if(p==null)continue;JSONArray b=p.optJSONArray("buttons");if(b==null)continue;for(int j=0;j<b.length();j++){JSONObject q=b.optJSONObject(j);if(q!=null&&q.optString("id").equals(folderId)&&q.optString("kind").equals("folder"))return p;}}
        return null;
    }
    String pagePath(JSONObject w,JSONObject p){
        if(w==null||p==null)return "";if(p==w)return w.optString("name");
        String name=p.optString("name"),fid=p.optString("parent_folder_id");
        if(fid.isEmpty())return w.optString("name")+" / "+name;
        JSONObject owner=folderOwner(w,fid);return (owner==null?w.optString("name"):pagePath(w,owner))+" / "+name;
    }
    JSONObject currentPage(){JSONObject w=pages.optJSONObject(page);if(w==null)return null;if(currentPageId.isEmpty())currentPageId=rootPageId(w);JSONObject p=findPage(w,currentPageId);if(p==null){currentPageId=rootPageId(w);p=w;}return p;}
    void backFolder(){
        JSONObject w=pages.optJSONObject(page),p=currentPage();if(w==null||p==null)return;
        String fid=p.optString("parent_folder_id");if(fid.isEmpty())return;
        JSONObject owner=folderOwner(w,fid);if(owner!=null){currentPageId=pageId(w,owner);render();}
    }
    void navigatePage(int delta){
        JSONObject w=pages.optJSONObject(page),p=currentPage();if(w==null||p==null||!p.optString("parent_folder_id").isEmpty())return;
        java.util.ArrayList<JSONObject> roots=new java.util.ArrayList<>();roots.add(w);JSONArray a=subpages(w);
        for(int i=0;i<a.length();i++){JSONObject q=a.optJSONObject(i);if(q!=null&&q.optString("parent_folder_id").isEmpty())roots.add(q);}
        if(roots.size()<2)return;int at=0;for(int i=0;i<roots.size();i++)if(pageId(w,roots.get(i)).equals(currentPageId)){at=i;break;}
        currentPageId=pageId(w,roots.get((at+delta+roots.size())%roots.size()));render();
    }
    void render(){
        final long renderedGen=gen;
        tabs.removeAllViews();pageTabs.removeAllViews();deck.removeAllViews();gauges.clear();dials.clear();sliders.clear();targets.clear();dynamicViews.clear();ui.removeCallbacks(dynamicClockTick);
        JSONObject workspace=pages.optJSONObject(page);if(workspace==null){theme(null);pageStrip.setVisibility(View.GONE);return;}
        JSONObject p=currentPage();theme(p);
        for(int i=0;i<pages.length();i++){final int index=i;JSONObject w=pages.optJSONObject(i);if(w==null)continue;TextView t=pill(w.optString("name"),()->{page=index;currentPageId=rootPageId(w);render();});t.setBackground(outline(i==page?0xff3b3023:PANEL,i==page?ACCENT:EDGE,9));t.setTextColor(i==page?ACCENT:INK);add(tabs,t);}
        String parentFolder=p.optString("parent_folder_id");boolean separatePages=!parentFolder.isEmpty();JSONArray navChildren=subpages(workspace);for(int i=0;i<navChildren.length();i++){JSONObject child=navChildren.optJSONObject(i);if(child!=null&&child.optString("parent_folder_id").isEmpty())separatePages=true;}pageStrip.setVisibility(separatePages?View.VISIBLE:View.GONE);
        if(!parentFolder.isEmpty()){
            add(pageTabs,pill("?  Back",()->backFolder()));
            TextView crumb=text(pagePath(workspace,p),11,MUTED);crumb.setPadding(dp(8),dp(8),dp(8),dp(8));add(pageTabs,crumb);
        }else{
            JSONObject home=workspace;TextView homeTab=pill(home.optString("name"),()->{currentPageId=rootPageId(workspace);render();});
            homeTab.setBackground(outline(PANEL,currentPageId.equals(rootPageId(workspace))?ACCENT:EDGE,9));homeTab.setTextColor(currentPageId.equals(rootPageId(workspace))?ACCENT:INK);add(pageTabs,homeTab);
            JSONArray children=subpages(workspace);for(int i=0;i<children.length();i++){JSONObject child=children.optJSONObject(i);if(child==null||!child.optString("parent_folder_id").isEmpty())continue;String id=child.optString("id");TextView tab=pill(child.optString("name"),()->{currentPageId=id;render();});tab.setBackground(outline(PANEL,id.equals(currentPageId)?ACCENT:EDGE,9));tab.setTextColor(id.equals(currentPageId)?ACCENT:INK);add(pageTabs,tab);}
        }
        JSONArray bs=p.optJSONArray("buttons");
        if(bs==null){LinearLayout empty=vertical();empty.setGravity(Gravity.CENTER);empty.addView(glyph("desktop-outline",56));TextView e=text("Connect your PC",20,INK);e.setTypeface(bold);e.setGravity(Gravity.CENTER);empty.addView(e);TextView hint=text("Pair with PC Companion to load your deck.",13,MUTED);hint.setGravity(Gravity.CENTER);empty.addView(hint);add(empty,iconPill("Pair device","key-outline",()->setup()));deck.addView(empty,new LinearLayout.LayoutParams(-1,dp(230)));return;}
        int cols=Math.max(1,Math.min(8,p.optInt("cols",3)));int rows=Math.max(1,Math.min(10,p.optInt("rows",4)));int count=Math.max(rows*cols,bs.length());rows=Math.max(rows,(count+cols-1)/cols);GridLayout grid=new GridLayout(this);grid.setColumnCount(cols);grid.setRowCount(rows);deck.addView(grid,new LinearLayout.LayoutParams(-1,-2));boolean[][] used=new boolean[rows][cols];
        int height=dp(Math.max(78,Math.min(150,getResources().getDisplayMetrics().widthPixels/getResources().getDisplayMetrics().density/cols-12)));
        for(int i=0;i<bs.length();i++){
            JSONObject b=bs.optJSONObject(i);if(b==null)continue;int x=b.optInt("x",i%cols),y=b.optInt("y",i/cols),w=Math.max(1,b.optInt("w",1)),h=Math.max(1,b.optInt("h",1));if(x<0||y<0||x+w>cols||y+h>rows)continue;boolean collision=false;for(int yy=y;yy<y+h;yy++)for(int xx=x;xx<x+w;xx++)if(used[yy][xx])collision=true;if(collision)continue;for(int yy=y;yy<y+h;yy++)for(int xx=x;xx<x+w;xx++)used[yy][xx]=true;LinearLayout tile=vertical();tile.setGravity(Gravity.CENTER);int color=ACCENT;if(b!=null)try{color=Color.parseColor(b.optString("color"));}catch(Exception ignored){}
            tile.setBackground(b==null?outline(PANEL,EDGE,10):keyBg());tile.setPadding(dp(4),dp(7),dp(4),dp(7));tile.setElevation(b==null?0:dp(3));GridLayout.LayoutParams lp=new GridLayout.LayoutParams(GridLayout.spec(y,h),GridLayout.spec(x,w,(float)w));lp.width=0;lp.height=height*h;lp.setMargins(dp(4),dp(4),dp(4),dp(5));grid.addView(tile,lp);
            if(b==null){tile.setAlpha(.35f);tile.addView(glyph("add-outline",22));continue;}
            String kind=b.optString("kind","button"),id=b.optString("id");
            TextView label=text(b.optString("label").toUpperCase(Locale.ROOT),cols>5?9:11,INK);label.setTypeface(semi);label.setGravity(Gravity.CENTER);label.setMaxLines(2);tile.addView(label,new LinearLayout.LayoutParams(-1,dp(cols>5?26:29)));
            if(kind.equals("dynamic")){JSONObject cfg=b.optJSONObject("widget");DynamicWidgetView live=new DynamicWidgetView(id,b.optString("label"),cfg);dynamicViews.put(id,live);tile.addView(live,new LinearLayout.LayoutParams(-1,0,1));live.update(monitor,dynamicHistory.get(live.metric));}
            else if(kind.equals("monitor")){TextView g=text(metric(b.optString("metric","cpu")),cols>5?16:24,INK);g.setTypeface(bold);g.setGravity(Gravity.CENTER);tile.addView(g,new LinearLayout.LayoutParams(-1,0,1));gauges.put(b.optString("metric","cpu")+":"+id,g);}
            else if(kind.equals("knob")){Dial d=new Dial(id,b.optJSONObject("dial"));dials.put(id,d);targets.put(id,b.optString("target","master"));tile.addView(d,new LinearLayout.LayoutParams(-1,0,1));}
            else if(kind.equals("touchpad")){TouchSurface pad=new TouchSurface(id,b.optJSONObject("touch"));tile.addView(pad,new LinearLayout.LayoutParams(-1,0,1));}
            else if(kind.equals("slider")){
                int value=controlValues.containsKey(id)?controlValues.get(id):50;
                TextView v=text(value+"%",18,INK);v.setTypeface(semi);v.setGravity(Gravity.CENTER);tile.addView(v,new LinearLayout.LayoutParams(-1,0,1));SeekBar bar=new SeekBar(this);bar.setMax(100);bar.setProgress(value);sliders.put(id,bar);targets.put(id,b.optString("target","master"));bar.setProgressTintList(android.content.res.ColorStateList.valueOf(ACCENT));bar.setThumbTintList(android.content.res.ColorStateList.valueOf(INK));tile.addView(bar,new LinearLayout.LayoutParams(-1,dp(29)));bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onProgressChanged(SeekBar a,int x,boolean user){v.setText(x+"%");if(user)controlValues.put(id,x);}public void onStartTrackingTouch(SeekBar a){editing.add(id);}public void onStopTrackingTouch(SeekBar a){editing.remove(id);if(renderedGen!=gen)return;sentAt.put(id,SystemClock.elapsedRealtime());send("/action",obj("id",id,"value",a.getProgress()));}});
            }else{
                Bitmap bm=null;try{String data=b.optString("image");if(!data.isEmpty()){byte[] bytes=android.util.Base64.decode(data,0);bm=BitmapFactory.decodeByteArray(bytes,0,bytes.length);}}catch(Exception ignored){}
                ImageView im=new ImageView(this);im.setImageBitmap(bm!=null?bm:basil(iconName(b)));im.setScaleType(ImageView.ScaleType.FIT_CENTER);im.setPadding(dp(6),dp(1),dp(6),dp(1));tile.addView(im,new LinearLayout.LayoutParams(dp(cols>5?29:46),0,1));
                tile.setContentDescription(b.optString("label"));tile.setOnClickListener(v->{if(renderedGen!=gen)return;v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);if(kind.equals("folder")){String targetPage=b.optString("target_page_id");if(!targetPage.isEmpty()&&findPage(workspace,targetPage)!=null){currentPageId=targetPage;render();return;}for(int j=0;j<pages.length();j++)if(pages.optJSONObject(j).optString("name").equals(b.optString("target"))){page=j;currentPageId=rootPageId(pages.optJSONObject(j));render();return;}}else if(kind.equals("audio"))audio();else if(kind.equals("integration")){String target=b.optString("target");if(target.equals("obs"))showOBS();else if(target.equals("ets2"))showTruck();else showBridge(target);}else send("/action",obj("id",id));});
                String hold=b.optString("hold"),dbl=b.optString("double");if(!hold.isEmpty()||!dbl.isEmpty()){
                    GestureDetector gd=new GestureDetector(this,new GestureDetector.SimpleOnGestureListener(){public boolean onDown(MotionEvent e){return true;}public boolean onSingleTapConfirmed(MotionEvent e){tile.performClick();return true;}public void onLongPress(MotionEvent e){if(renderedGen!=gen)return;if(!hold.isEmpty()){tile.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);send("/action",obj("id",hold));}}public boolean onDoubleTap(MotionEvent e){if(renderedGen!=gen)return true;if(!dbl.isEmpty()){tile.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);send("/action",obj("id",dbl));}else tile.performClick();return true;}public boolean onFling(MotionEvent a,MotionEvent z,float vx,float vy){if(a!=null&&Math.abs(z.getX()-a.getX())>dp(70)&&Math.abs(vx)>Math.abs(vy)){navigatePage(vx<0?1:-1);return true;}return false;}});
                    tile.setOnTouchListener((v,e)->gd.onTouchEvent(e));
                }
                android.util.TypedValue tv=new android.util.TypedValue();if(getTheme().resolveAttribute(android.R.attr.selectableItemBackground,tv,true))tile.setForeground(getDrawable(tv.resourceId));
            }
            View accent=new View(this);accent.setBackground(bg(color,3));LinearLayout.LayoutParams stripe=new LinearLayout.LayoutParams(dp(cols>5?19:35),dp(3));stripe.topMargin=dp(5);tile.addView(accent,stripe);
        }
        boolean hasClock=false;for(DynamicWidgetView v:dynamicViews.values())if(v.type.equals("clock"))hasClock=true;if(hasClock)ui.post(dynamicClockTick);
        for(int y=0;y<rows;y++)for(int x=0;x<cols;x++)if(!used[y][x]){View empty=new View(this);empty.setBackground(outline(PANEL,EDGE,9));empty.setAlpha(.3f);GridLayout.LayoutParams lp=new GridLayout.LayoutParams(GridLayout.spec(y),GridLayout.spec(x,1,1f));lp.width=0;lp.height=height;lp.setMargins(dp(4),dp(4),dp(4),dp(5));grid.addView(empty,lp);}
    }
    void tools(){new AlertDialog.Builder(this).setTitle("Remote tools").setItems(new String[]{"Touchpad","Keyboard","Audio mixer","Discover PCs","Wake-on-LAN","About / licenses","Paired computers","Fullscreen","Diagnostics","System monitor","Landscape / portrait","Application integrations","Multi-PC Operations Center","Smart Desk Experience","Daily Productivity","Notification Center / Intelligent Deck"},(d,i)->{if(i==0)touchpad();else if(i==1)keyboard();else if(i==2)audio();else if(i==3)discover();else if(i==4)wake();else if(i==5)credits();else if(i==6)choosePC();else if(i==7)setFullscreen();else if(i==8)diagnostics();else if(i==9)dashboard();else if(i==11)integrationCenter();else if(i==12)fleet();else if(i==13)smart.settings();else if(i==14)productivity.menu();else if(i==15)intelligent.show();else setRequestedOrientation(getResources().getConfiguration().orientation==Configuration.ORIENTATION_LANDSCAPE?android.content.pm.ActivityInfo.SCREEN_ORIENTATION_PORTRAIT:android.content.pm.ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);}).show();}
    void integrationCenter(){
        if(!ready||net==null){status("Connect your PC first",false);return;}
        long g=gen;Net n=net;worker.execute(()->{try{JSONObject result=n.post("/integration/state",obj());ui.post(()->{if(g!=gen||n!=net||!ready)return;LinearLayout list=vertical();list.setPadding(dp(14),dp(8),dp(14),dp(8));JSONArray apps=result.optJSONArray("apps");if(apps!=null)for(int i=0;i<apps.length();i++){JSONObject q=apps.optJSONObject(i);if(q!=null){String app=q.optString("id");list.addView(text(q.optString("name")+" / "+(q.optBoolean("running")?"Running":"Not detected")+" • "+q.optString("mode"),13,INK));if(app.equals("obs"))list.addView(iconPill("OBS Dashboard","video-outline",()->showOBS()));else if(app.equals("ets2"))list.addView(iconPill("Truck telemetry","map-location-outline",()->showTruck()));else if(Arrays.asList("figma","photoshop","vscode","blender","illustrator","word","excel","powerpoint","outlook").contains(app))list.addView(iconPill(app+" / Live controls","apps-outline",()->showBridge(app)));}}ScrollView sc=new ScrollView(this);sc.addView(list);new AlertDialog.Builder(this).setTitle("Application integrations").setView(sc).setPositiveButton("Close",null).show();});}catch(Exception ex){ui.post(()->{if(g==gen)status("Integration unavailable / check PC version and Advanced permission",false);});}});
    }
    boolean canControlIntegration(String app){
        if(integrationControl==null)return true; // V2.6 server compatibility
        for(int i=0;i<integrationControl.length();i++)if(app.equals(integrationControl.optString(i)))return true;
        return false;
    }
    void obsCommand(long generation,long epoch,String op,JSONObject params,boolean confirm){
        Runnable action=()->{if(generation!=gen||epoch!=commandEpoch||!ready||!canControlIntegration("obs")||!obsState.optString("status").equals("ready")||SystemClock.elapsedRealtime()-obsUpdated>6500){status("Session or OBS state expired — command not sent",false);return;}send("/integration/action",obj("app_id","obs","op",op,"params",params));};
        if(confirm)new AlertDialog.Builder(this).setTitle("Confirm OBS action").setMessage(op.replace('_',' ')+" on the connected PC?").setNegativeButton("Cancel",null).setPositiveButton("Confirm",(d,i)->action.run()).show();else action.run();
    }
    void bridgeCommand(long g,long epoch,String app,String op,JSONObject params){
        if(g!=gen||epoch!=commandEpoch||!ready||!canControlIntegration(app)||SystemClock.elapsedRealtime()-obsUpdated>6500||bridgeStates.optJSONObject(app)==null||!bridgeStates.optJSONObject(app).optString("status").equals("ready")){status("Session or bridge state expired — not sent",false);return;}
        send("/integration/action",obj("app_id",app,"op",op,"params",params));
    }
    void bridgeNumber(long g,long epoch,String app,String op,String title,double value){
        EditText e=new EditText(this);e.setInputType(android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_SIGNED|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);e.setText(String.valueOf(value));
        new AlertDialog.Builder(this).setTitle(title).setView(e).setNegativeButton("Cancel",null).setPositiveButton("Apply",(d,i)->{try{String v=e.getText().toString();JSONObject p=app.equals("blender")&&op.equals("frame")?obj("value",Integer.parseInt(v.replaceFirst("\\.0$",""))):obj("value",Double.parseDouble(v));bridgeCommand(g,epoch,app,op,p);}catch(Exception x){status("Invalid value",false);}}).show();
    }
    void showBridge(String app){
        if(!ready){status("Connect your PC first",false);return;}
        final long g=gen,epoch=commandEpoch;LinearLayout content=vertical();content.setPadding(dp(14),dp(8),dp(14),dp(8));ScrollView sc=new ScrollView(this);sc.addView(content);
        AlertDialog d=new AlertDialog.Builder(this).setTitle(app+" / Local bridge").setView(sc).setPositiveButton("Close",null).create();TextView summary=text("Waiting for bridge",14,INK);content.addView(summary);LinearLayout actions=vertical();content.addView(actions);final String[] shown={""};
        Runnable refresh=new Runnable(){public void run(){if(!d.isShowing())return;if(g!=gen||epoch!=commandEpoch||!ready){d.dismiss();return;}
            JSONObject b=bridgeStates.optJSONObject(app);if(b==null)b=new JSONObject();JSONObject st=b.optJSONObject("state");if(st==null)st=new JSONObject();String state=SystemClock.elapsedRealtime()-obsUpdated>6500?"stale":b.optString("status","unavailable");
            JSONObject last=b.optJSONObject("last_result");StringBuilder sb=new StringBuilder("Bridge: "+state);Iterator<String> fields=st.keys();while(fields.hasNext()){String k=fields.next();sb.append("\n").append(k).append(": ").append(st.optString(k));}if(last!=null)sb.append("\nLast command: ").append(last.optString("status"));summary.setText(sb.toString());
            boolean usable=state.equals("ready")&&canControlIntegration(app)&&!b.optBoolean("busy");String availability=state+usable+b.optBoolean("busy")+canControlIntegration(app);if(!availability.equals(shown[0])||actions.getChildCount()==0){shown[0]=availability;actions.removeAllViews();
                if(!usable)actions.addView(text(state.equals("denied")||!canControlIntegration(app)?"Application control not permitted on this device.":b.optBoolean("busy")?"Waiting for previous command acknowledgement.":"Arm the bridge in PC Integration Center, open the matching local plugin, and paste the setup code.",13,MUTED));
                else {
                    String[] ops;
                    switch(app){
                        case "vscode":ops=new String[]{"format","comment","terminal","palette","save","debug_continue","debug_stop","debug_step_over","debug_step_into","debug_step_out","find","explorer","problems"};break;
                        case "figma":ops=new String[]{"zoom_selection","zoom_fit","align_left","align_right","align_top","align_bottom","align_center","align_middle","zoom","opacity","width","height"};break;
                        case "photoshop":ops=new String[]{"show_layers","hide_layers","opacity","fill_opacity","lock_layers","unlock_layers"};break;
                        case "illustrator":ops=new String[]{"opacity","stroke_width","artboard_prev","artboard_next"};break;
                        case "word":ops=new String[]{"bold","italic","font_size","align_left","align_center","align_right"};break;
                        case "excel":ops=new String[]{"bold","font_size","wrap","sheet_prev","sheet_next"};break;
                        case "powerpoint":ops=new String[]{"slide_prev","slide_next","slide_first","slide_last","black_screen"};break;
                        case "outlook":ops=new String[]{"mail","calendar","people","tasks"};break;
                        default:ops=new String[]{"frame_prev","frame_next","frame_first","frame_last","play_pause","frame","select_all","deselect_all","toggle_edit_mode"};
                    }
                    for(String op:ops)actions.addView(pill(op.replace('_',' '),()->{
                        JSONObject live=bridgeStates.optJSONObject(app);JSONObject values=live==null?null:live.optJSONObject("state");
                        if(Arrays.asList("zoom","opacity","frame","width","height","fill_opacity","stroke_width","font_size").contains(op)){double val=values==null?0:values.optDouble(op,0);bridgeNumber(g,epoch,app,op,op+" value",val);}
                        else bridgeCommand(g,epoch,app,op,obj());
                    }));
                }
            }ui.postDelayed(this,800);
        }};
        d.show();ui.post(refresh);
    }
    void showTruck(){
        if(!ready){status("Connect PC first",false);return;}
        final long g=gen,ep=commandEpoch;LinearLayout l=vertical();l.setPadding(dp(16),dp(12),dp(16),dp(12));
        TextView status=text("Waiting for SCS SDK",14,INK);l.addView(status);
        TextView speed=text("â€” km/h",36,INK),rpm=text("â€” RPM",25,INK),fuel=text("â€” L",25,INK),gear=text("â€”",25,INK);
        for(TextView tv:new TextView[]{speed,rpm,fuel,gear}){tv.setPadding(dp(12),dp(12),dp(12),dp(12));tv.setBackground(bg(PANEL,12));l.addView(tv);}
        ProgressBar speedBar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);speedBar.setMax(140);l.addView(speedBar);
        ProgressBar rpmBar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);rpmBar.setMax(3500);l.addView(rpmBar);
        l.addView(text("Read-only SCS telemetry. No data is simulated. Fuel is in litres; capacity is not assumed.",12,MUTED));
        AlertDialog d=new AlertDialog.Builder(this).setTitle("ETS2 / ATS Truck Dashboard").setView(l).setPositiveButton("Close",null).create();
        Runnable refresh=new Runnable(){public void run(){if(!d.isShowing())return;if(g!=gen||ep!=commandEpoch||!ready){d.dismiss();return;}
            JSONObject s=truckState;String st=SystemClock.elapsedRealtime()-obsUpdated>6500?"stale":s.optString("status","offline");boolean live=st.equals("ready")||st.equals("paused");
            status.setText("SCS SDK / "+st+(live?" / "+s.optString("game",""):""));
            speed.setText(live&&s.has("speed_kmh")?s.optString("speed_kmh")+" km/h":"â€” km/h");rpm.setText(live&&s.has("rpm")?s.optString("rpm")+" RPM":"â€” RPM");fuel.setText(live&&s.has("fuel_l")?s.optString("fuel_l")+" L fuel":"â€” L fuel");gear.setText(live&&s.has("gear")?"Gear "+s.optString("gear"):"Gear â€”");
            speedBar.setProgress(live?(int)Math.abs(s.optDouble("speed_kmh",0)):0);rpmBar.setProgress(live?s.optInt("rpm",0):0);ui.postDelayed(this,600);
        }};d.show();ui.post(refresh);
    }
    void showOBS(){
        final long g=gen,epoch=commandEpoch;if(!ready)return;LinearLayout content=vertical();content.setPadding(dp(14),dp(8),dp(14),dp(8));ScrollView sc=new ScrollView(this);sc.addView(content);
        AlertDialog d=new AlertDialog.Builder(this).setTitle("OBS Control Center").setView(sc).setPositiveButton("Close",null).create();
        TextView summary=text("Waiting for OBS state",14,INK);content.addView(summary);
        LinearLayout meterPanel=vertical();content.addView(meterPanel);LinearLayout controls=vertical();content.addView(controls);final String[] previous={""},meterNames={""};final boolean[] dragging={false};final Map<String,ProgressBar> meterBars=new HashMap<>();final Map<String,TextView> meterLabels=new HashMap<>();
        Runnable refresh=new Runnable(){public void run(){if(!d.isShowing())return;if(g!=gen||epoch!=commandEpoch||!ready){d.dismiss();return;}
            JSONObject s=obsState;String state=s.optString("status","unavailable");if(SystemClock.elapsedRealtime()-obsUpdated>6500)state="stale";
            boolean permitted=canControlIntegration("obs");
            summary.setText(state.equals("ready")?"OBS / ready • "+s.optString("event_status","polling")+"\nProgram: "+s.optString("scene","—")+"   Preview: "+s.optString("preview_scene","—")+"\nFPS: "+s.optString("fps","—")+"   Recording: "+s.optBoolean("recording")+"   Streaming: "+s.optBoolean("streaming")+"\n"+s.optString("stream_time","")+(permitted?"":"\nView-only device"):"OBS / "+state+"\nScene and output state not confirmed.");
            JSONObject levels=state.equals("ready")?s.optJSONObject("meters"):null;
            ArrayList<String> names=new ArrayList<>();if(levels!=null){Iterator<String> it=levels.keys();while(it.hasNext()&&names.size()<16)names.add(it.next());Collections.sort(names);}
            String mk=state+"|"+s.optBoolean("meters_enabled")+"|"+names;
            if(!mk.equals(meterNames[0])){
                meterNames[0]=mk;meterPanel.removeAllViews();meterBars.clear();meterLabels.clear();
                if(state.equals("ready")){
                    meterPanel.addView(text("AUDIO PEAK METER / OBS SAMPLES",12,ACCENT));
                    if(names.isEmpty())meterPanel.addView(text(s.optBoolean("meters_enabled")?"Waiting for active input samples":"Enable peak meters on PC to display audio levels",12,MUTED));
                    for(String name:names){
                        TextView label=text(name,12,INK);meterPanel.addView(label);meterLabels.put(name,label);
                        ProgressBar bar=new ProgressBar(MainActivity.this,null,android.R.attr.progressBarStyleHorizontal);bar.setMax(60);bar.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff77cba0));meterPanel.addView(bar,new LinearLayout.LayoutParams(-1,dp(8)));meterBars.put(name,bar);
                    }
                }
            }
            if(levels!=null)for(String name:names){double db=levels.optDouble(name,Double.NaN);if(Double.isNaN(db))continue;int progress=Math.max(0,Math.min(60,(int)Math.round(db+60)));ProgressBar bar=meterBars.get(name);if(bar!=null){bar.setProgress(progress);bar.setProgressTintList(android.content.res.ColorStateList.valueOf(db>=-3?0xffdf7373:db>=-12?0xfff1a85d:0xff77cba0));}TextView label=meterLabels.get(name);if(label!=null)label.setText(String.format(Locale.ROOT,"%s / %.1f dBFS peak",name,db));}
            String key=state+permitted+s.optString("scenes")+s.optString("scene")+s.optString("preview_scene")+s.optString("sources")+s.optString("filters")+s.optString("detail_status")+s.optString("inputs")+s.optString("output_enabled")+s.optString("studio");
            if(!key.equals(previous[0])&&!dragging[0]){
                previous[0]=key;controls.removeAllViews();
                if(state.equals("ready")&&permitted){
                    controls.addView(text("SCENES / PROGRAM",12,ACCENT));
                    JSONArray scenes=s.optJSONArray("scenes");if(scenes!=null)for(int i=0;i<scenes.length();i++){String name=scenes.optString(i);controls.addView(pill((name.equals(s.optString("scene"))?"● ":"")+"Program: "+name,()->obsCommand(g,epoch,"scene",obj("name",name),false)));}
                    if(s.optBoolean("studio")&&s.has("preview_scene")){
                        controls.addView(text("SCENES / PREVIEW",12,ACCENT));if(scenes!=null)for(int i=0;i<scenes.length();i++){String name=scenes.optString(i);controls.addView(pill((name.equals(s.optString("preview_scene"))?"● ":"")+"Preview: "+name,()->obsCommand(g,epoch,"preview_scene",obj("name",name),false)));}
                    }
                    if(s.has("sources")){
                        String program=s.optString("scene");controls.addView(text("PROGRAM SOURCES / "+s.optString("detail_status","unavailable"),12,ACCENT));
                        JSONArray sources=s.optJSONArray("sources");if(sources!=null)for(int i=0;i<sources.length();i++){JSONObject q=sources.optJSONObject(i);if(q==null)continue;String name=q.optString("source");int id=q.optInt("item_id",-1);boolean enabled=q.optBoolean("enabled");controls.addView(pill((enabled?"Hide: ":"Show: ")+name,()->obsCommand(g,epoch,"source_enabled",obj("scene",program,"item_id",id,"source",name,"enabled",!enabled),false)));}
                        controls.addView(text("SOURCE FILTERS",12,ACCENT));JSONArray filters=s.optJSONArray("filters");if(filters!=null)for(int i=0;i<filters.length();i++){JSONObject q=filters.optJSONObject(i);if(q==null)continue;String source=q.optString("source"),filter=q.optString("filter");boolean enabled=q.optBoolean("enabled");controls.addView(pill((enabled?"Disable: ":"Enable: ")+source+" / "+filter,()->obsCommand(g,epoch,"filter_enabled",obj("scene",program,"source",source,"filter",filter,"enabled",!enabled),false)));}
                    }
                    controls.addView(text("AUDIO INPUTS",12,ACCENT));
                    JSONArray inputs=s.optJSONArray("inputs");if(inputs!=null)for(int i=0;i<inputs.length();i++){JSONObject input=inputs.optJSONObject(i);if(input==null)continue;String name=input.optString("name");boolean muted=input.optBoolean("muted");controls.addView(text(name+" • "+input.optInt("volume")+"%",13,INK));SeekBar bar=new SeekBar(MainActivity.this);bar.setMax(100);bar.setProgress(input.optInt("volume"));bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onProgressChanged(SeekBar b,int value,boolean user){}public void onStartTrackingTouch(SeekBar b){dragging[0]=true;}public void onStopTrackingTouch(SeekBar b){dragging[0]=false;obsCommand(g,epoch,"input_volume",obj("name",name,"value",b.getProgress()),false);}});controls.addView(bar);controls.addView(pill(muted?"Unmute":"Mute",()->obsCommand(g,epoch,"input_mute",obj("name",name,"muted",!muted),false)));}
                    controls.addView(pill(s.optBoolean("studio")?"Disable Studio mode":"Enable Studio mode",()->obsCommand(g,epoch,s.optBoolean("studio")?"studio_off":"studio_on",obj(),false)));
                    controls.addView(pill("Transition",()->obsCommand(g,epoch,"transition",obj(),false)));
                    if(s.optBoolean("output_enabled"))for(String op:new String[]{"record_start","record_stop","record_pause","record_resume","stream_start","stream_stop","replay_start","replay_save","replay_stop"})controls.addView(pill(op.replace('_',' '),()->obsCommand(g,epoch,op,obj(),true)));
                    else controls.addView(text("Output controls disabled on PC.",12,MUTED));
                }else controls.addView(text(state.equals("denied")||!permitted?"Application control not permitted on this device.":"Configure OBS in PC Companion → Integration Center. State is not confirmed.",13,MUTED));
            }ui.postDelayed(this,800);
        }};
        d.show();ui.post(refresh);
    }
    void wake(){
        LinearLayout l=vertical();EditText mac=new EditText(this);mac.setHint("MAC address AA:BB:CC:DD:EE:FF");l.addView(mac);
        EditText ip=new EditText(this);ip.setHint("LAN broadcast");ip.setText("255.255.255.255");l.addView(ip);
        new AlertDialog.Builder(this).setTitle("Wake your PC (BIOS/WOL must be enabled)").setView(l).setNegativeButton("Cancel",null).setPositiveButton("Send",(d,i)->{
            String m=mac.getText().toString().trim().replace(":","").replace("-",""),h=ip.getText().toString().trim();
            if(!m.matches("[0-9a-fA-F]{12}")||!(h.equals("255.255.255.255")||validIP(h))){status("Invalid MAC or broadcast",false);return;}
            worker.execute(()->{try(java.net.DatagramSocket sock=new java.net.DatagramSocket()){
                byte[] packet=new byte[102];java.util.Arrays.fill(packet,0,6,(byte)255);for(int j=0;j<16;j++)for(int k=0;k<6;k++)packet[6+j*6+k]=(byte)Integer.parseInt(m.substring(k*2,k*2+2),16);
                sock.setBroadcast(true);sock.send(new java.net.DatagramPacket(packet,packet.length,java.net.InetAddress.getByName(h),9));ui.post(()->status("Wake packet sent (PC state not confirmed)",true));
            }catch(Exception ex){ui.post(()->status("Wake failed",false));}});
        }).show();
    }
    void keyboard(){LinearLayout l=vertical();EditText e=new EditText(this);e.setHint("Unicode text");l.addView(e);l.addView(pill("Send text",()->{send("/text",obj("text",e.getText().toString()));e.setText("");}));LinearLayout mods=horizontal();CheckBox ctrl=new CheckBox(this),alt=new CheckBox(this),shift=new CheckBox(this),win=new CheckBox(this);ctrl.setText("Ctrl");alt.setText("Alt");shift.setText("Shift");win.setText("Win");for(CheckBox c:new CheckBox[]{ctrl,alt,shift,win})mods.addView(c);l.addView(mods);String[][] keys={{"ESC","TAB","ENTER","BACKSPACE"},{"UP","DOWN","LEFT","RIGHT"},{"F1","F2","F3","F4"},{"F5","F6","F7","F8"},{"F9","F10","F11","F12"},{"SPACE","DELETE"}};for(String[] row:keys){LinearLayout r=horizontal();for(String k:row)add(r,pill(k,()->{JSONArray a=new JSONArray();if(ctrl.isChecked())a.put("CTRL");if(alt.isChecked())a.put("ALT");if(shift.isChecked())a.put("SHIFT");if(win.isChecked())a.put("WIN");a.put(k);send("/key",obj("keys",a));}));l.addView(r);}EditText key=new EditText(this);key.setHint("Letter or number A–Z / 0–9");l.addView(key);l.addView(pill("Send shortcut",()->{String k=key.getText().toString().trim().toUpperCase(Locale.ROOT);if(!k.matches("[A-Z0-9]"))return;JSONArray a=new JSONArray();if(ctrl.isChecked())a.put("CTRL");if(alt.isChecked())a.put("ALT");if(shift.isChecked())a.put("SHIFT");if(win.isChecked())a.put("WIN");a.put(k);send("/key",obj("keys",a));}));ScrollView sc=new ScrollView(this);sc.addView(l);new AlertDialog.Builder(this).setTitle("Remote keyboard").setView(sc).setPositiveButton("Close",null).show();}
    void touchpad(){LinearLayout l=vertical();TouchSurface pad=new TouchSurface("touchpad-tool",new JSONObject());l.addView(pad,new LinearLayout.LayoutParams(-1,dp(240)));
        LinearLayout buttons=horizontal();for(String op:new String[]{"left","right","middle","scroll"})add(buttons,pill(op,()->send("/pointer",obj("op",op,"dy",120))));l.addView(buttons);
        l.addView(text("One-finger pointer ? tap to click ? long-press right-click ? two-finger scroll ? three-finger page swipe",11,MUTED));
        new AlertDialog.Builder(this).setTitle("Remote touchpad").setView(l).setPositiveButton("Close",null).show();}
    void audio(){if(!ready||net==null)return;Net n=net;long audioGen=gen;worker.execute(()->{try{JSONArray sessions=n.post("/audio",obj()).getJSONArray("sessions");ui.post(()->{if(audioGen!=gen)return;LinearLayout l=vertical();for(int i=0;i<sessions.length();i++){JSONObject s=sessions.optJSONObject(i);String name=s.optString("name");LinearLayout ar=horizontal();ar.addView(text(name,14,INK),new LinearLayout.LayoutParams(0,-2,1));CheckBox mute=new CheckBox(this);mute.setText("Mute");mute.setChecked(s.optBoolean("muted"));mute.setOnCheckedChangeListener((v,on)->{if(audioGen==gen)send("/mute",obj("target",name,"muted",on));});ar.addView(mute);l.addView(ar);SeekBar bar=new SeekBar(this);bar.setMax(100);bar.setProgress(s.optInt("volume"));l.addView(bar);bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onProgressChanged(SeekBar a,int v,boolean u){}public void onStartTrackingTouch(SeekBar a){}public void onStopTrackingTouch(SeekBar a){if(audioGen==gen)send("/volume",obj("target",name,"value",a.getProgress()));}});}ScrollView scroll=new ScrollView(this);scroll.addView(l);new AlertDialog.Builder(this).setTitle("Application audio mixer").setView(scroll).setPositiveButton("Close",null).show();});}catch(Exception e){ui.post(()->status("Audio mixer unavailable",false));}});}
    @Override public boolean dispatchTouchEvent(MotionEvent e){
        if(intelligent!=null){intelligent.touch();int action=e.getActionMasked();if(action==MotionEvent.ACTION_DOWN)intelligent.touching=true;else if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL)intelligent.touching=false;}
        if(e.getActionMasked()==MotionEvent.ACTION_DOWN){swipeX=e.getRawX();swipeY=e.getRawY();android.graphics.Rect rect=new android.graphics.Rect();swipeTracking=deck!=null&&deck.getGlobalVisibleRect(rect)&&rect.contains((int)swipeX,(int)swipeY);}
        if(e.getActionMasked()==MotionEvent.ACTION_UP&&swipeTracking&&editing.isEmpty()&&Math.abs(e.getRawX()-swipeX)>dp(95)&&Math.abs(e.getRawX()-swipeX)>2*Math.abs(e.getRawY()-swipeY)){
            MotionEvent cancel=MotionEvent.obtain(e);cancel.setAction(MotionEvent.ACTION_CANCEL);super.dispatchTouchEvent(cancel);cancel.recycle();navigatePage(e.getRawX()<swipeX?1:-1);swipeTracking=false;return true;}
        return super.dispatchTouchEvent(e);
    }
    @Override public void onBackPressed(){
        JSONObject p=currentPage();
        if(p!=null&&!p.optString("parent_folder_id").isEmpty()){backFolder();return;}
        super.onBackPressed();
    }
    @Override public void onConfigurationChanged(Configuration c){super.onConfigurationChanged(c);render();}
    @Override protected void onDestroy(){if(intelligent!=null)intelligent.close();if(productivity!=null)productivity.close();if(smart!=null)smart.close();if(deskDisplay!=null)deskDisplay.close();if(fleetCenter!=null)fleetCenter.close();closed=true;ui.removeCallbacks(dynamicClockTick);gen++;closeSocket();if(networkCallback!=null&&connectivity!=null)try{connectivity.unregisterNetworkCallback(networkCallback);}catch(Exception ignored){}worker.shutdownNow();commands.shutdownNow();events.shutdownNow();super.onDestroy();}
}
