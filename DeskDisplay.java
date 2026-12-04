package vn.streamdesk.remote;
import android.app.Dialog;
import android.content.pm.ActivityInfo;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.view.*;
import android.widget.*;
import android.os.*;
import org.json.*;
import java.util.*;
import java.util.concurrent.*;

final class DeskDisplay {
    final MainActivity a;
    final Handler h=new Handler(Looper.getMainLooper());
    final ExecutorService io=Executors.newSingleThreadExecutor();
    Dialog dialog; int oldOrientation,page=0; boolean loading,inputAllowed=false;
    long lastPoll=0, lastGood=0, seenGen=-1, mediaAt=0;
    JSONObject layout=defaults(), media=new JSONObject(), weather=new JSONObject();
    long lastTouch=SystemClock.elapsedRealtime(); int shift=-1; boolean dimmed=false; String lastActive="";
    String layoutKey="", artKey="", source=""; Bitmap artwork;
    LinearLayout root, body, tabs, header; boolean portrait=false; String appliedOrientation=""; TextView connection, back, lockButton, settingsButton; HorizontalScrollView strip;
    final DisplayLockState lock=new DisplayLockState(SystemClock.elapsedRealtime());
    final SharedPreferences lockPrefs;
    String deviceKey="", wantedPage="";
    boolean pagePending=true, touchDown=false, swallowGesture=false;
    android.app.AlertDialog popup;
    final Runnable unlockTask=()->{if(dialog!=null&&dialog.isShowing()&&root.hasWindowFocus()&&swallowGesture&&lock.finishHold(SystemClock.elapsedRealtime())){lastTouch=SystemClock.elapsedRealtime();applyLock();persistLock();lockButton.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);}};
    final ArrayList<Tile> tiles=new ArrayList<>();
    DeskDisplay(MainActivity a){this.a=a;lockPrefs=a.getSharedPreferences("display_lock_v38",android.content.Context.MODE_PRIVATE);
        lock.delay=DisplayLockState.validDelay(lockPrefs.getInt("delay",DisplayLockState.DEFAULT_DELAY));
        lock.clean=lockPrefs.getBoolean("clean",DisplayLockState.DEFAULT_CLEAN);lock.remember=lockPrefs.getBoolean("remember",DisplayLockState.DEFAULT_REMEMBER);restoreDevice();}
    String identity(){return a.net==null?"local":a.net.pin;}
    void restoreDevice(){deviceKey=identity();wantedPage=lock.remember?lockPrefs.getString("page."+deviceKey,""):"";pagePending=true;
        lock.setLocked(lock.remember&&lockPrefs.getBoolean("locked."+deviceKey,false),SystemClock.elapsedRealtime());}
    String selectedPage(){JSONArray p=layout.optJSONArray("pages");JSONObject q=p==null?null:p.optJSONObject(page);return q==null?"":q.optString("name","");}
    void persistLock(){if(!lock.remember)return;SharedPreferences.Editor e=lockPrefs.edit().putBoolean("locked."+deviceKey,lock.locked);
        if(!pagePending&&!selectedPage().isEmpty())e.putString("page."+deviceKey,selectedPage());e.apply();}
    void restorePage(JSONArray pages){if(!pagePending)return;String[] names=new String[pages.length()];for(int i=0;i<names.length;i++){JSONObject q=pages.optJSONObject(i);names[i]=q==null?"":q.optString("name");}
        int found=DisplayLockState.findPage(wantedPage,names,0);page=found;pagePending=false;if(!wantedPage.isEmpty())lastActive=a.active;wantedPage="";}
    void applyLock(){if(lockButton==null)return;lockButton.setText(lock.locked?"HOLD 2s TO UNLOCK":"LOCK");lockButton.setTextColor(lock.locked?0xfff1a85d:0xff73d8b6);
        lockButton.setContentDescription(lock.locked?"Display locked. Hold for two seconds to unlock":"Lock display");
        int visibility=lock.hideNavigation()?View.GONE:View.VISIBLE;back.setVisibility(visibility);strip.setVisibility(visibility);settingsButton.setVisibility(visibility);
        back.setEnabled(!lock.locked);settingsButton.setEnabled(!lock.locked);
        body.setImportantForAccessibility(lock.locked?View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS:View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        strip.setImportantForAccessibility(lock.locked?View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS:View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        for(Tile t:tiles)t.update(a.ready?a.monitor:new JSONObject(),a.ready);}
    void setLocked(boolean value){cancelHold();lock.setLocked(value,SystemClock.elapsedRealtime());applyLock();persistLock();}
    void cancelHold(){h.removeCallbacks(unlockTask);lock.cancelHold();}
    boolean unlockHit(MotionEvent e){if(lockButton==null||!lockButton.isShown())return false;int[] xy=new int[2];lockButton.getLocationOnScreen(xy);return e.getRawX()>=xy[0]&&e.getRawX()<xy[0]+lockButton.getWidth()&&e.getRawY()>=xy[1]&&e.getRawY()<xy[1]+lockButton.getHeight();}
    void settings(){if(lock.locked)return;LinearLayout panel=a.vertical();panel.setPadding(a.dp(18),a.dp(8),a.dp(18),a.dp(8));
        CheckBox auto=new CheckBox(a);auto.setText("Auto Lock");auto.setChecked(lock.delay>0);panel.addView(auto);
        Spinner delay=new Spinner(a);String[] labels={"15 seconds","30 seconds","60 seconds","5 minutes"};int[] values={15,30,60,300};ArrayAdapter<String> adapter=new ArrayAdapter<>(a,android.R.layout.simple_spinner_dropdown_item,labels);delay.setAdapter(adapter);int index=1;for(int i=0;i<values.length;i++)if(values[i]==lock.delay)index=i;delay.setSelection(index);delay.setEnabled(auto.isChecked());auto.setOnCheckedChangeListener((b,on)->delay.setEnabled(on));panel.addView(delay);
        CheckBox clean=new CheckBox(a);clean.setText("Clean Display — hide navigation when locked");clean.setChecked(lock.clean);panel.addView(clean);
        CheckBox remember=new CheckBox(a);remember.setText("Remember Display — page and lock state per PC");remember.setChecked(lock.remember);panel.addView(remember);
        panel.addView(a.text("Locked mode blocks dashboard touches only. Android Home and system controls remain available.",12,0xffa3abbc));
        popup=new android.app.AlertDialog.Builder(a).setTitle("Display Lock Settings").setView(panel).setNegativeButton("Cancel",null).setPositiveButton("Save",(d,i)->{
            lock.delay=auto.isChecked()?values[delay.getSelectedItemPosition()]:0;lock.clean=clean.isChecked();lock.remember=remember.isChecked();SharedPreferences.Editor e=lockPrefs.edit().putInt("delay",lock.delay).putBoolean("clean",lock.clean).putBoolean("remember",lock.remember);
            if(!lock.remember)for(String k:lockPrefs.getAll().keySet())if(k.startsWith("page.")||k.startsWith("locked.")||k.startsWith("stack."))e.remove(k);e.apply();persistLock();applyLock();}).create();
        popup.setOnDismissListener(d->{popup=null;lock.touch(SystemClock.elapsedRealtime());lastTouch=SystemClock.elapsedRealtime();});popup.show();}
    void close(){if(dialog!=null&&dialog.isShowing())dialog.dismiss();}
    static JSONObject defaults(){try{return new JSONObject("{\"pages\":[{\"name\":\"Overview\",\"rows\":[[{\"kind\":\"clock\"},{\"kind\":\"media\"}],[{\"kind\":\"cpu\"},{\"kind\":\"gpu\"},{\"kind\":\"ram\"},{\"kind\":\"network\"}]]}]}");}catch(Exception e){throw new IllegalStateException(e);}}
    TextView label(String s,int size,int color){TextView t=a.text(s,size,color);t.setSingleLine(true);t.setEllipsize(android.text.TextUtils.TruncateAt.END);return t;}
    LinearLayout card(){LinearLayout l=a.vertical();l.setPadding(a.dp(10),a.dp(6),a.dp(10),a.dp(6));l.setBackground(a.outline(0xff17191f,0xff292c34,12));return l;}
    void key(String k){if(!lock.allowControls()||!a.ready||!inputAllowed)return;
        if(layout.optInt("schema")==37&&media.optString("status").equals("ready")&&!media.optString("source").isEmpty()){
            String op=k.equals("MEDIA_PREV")?"previous":k.equals("MEDIA_NEXT")?"next":"toggle";a.send("/desk/media/action",a.obj("op",op,"source",media.optString("source")));
        }else if(source.isEmpty())a.send("/key",a.obj("keys",new JSONArray().put(k)));}
    void chooseSource(){if(lock.locked)return;JSONArray list=media.optJSONArray("sources");if(list==null)return;ArrayList<String> names=new ArrayList<>();names.add("Windows current session");for(int i=0;i<list.length();i++)if(!list.optString(i).isEmpty()&&!names.contains(list.optString(i)))names.add(list.optString(i));
        popup=new android.app.AlertDialog.Builder(a).setTitle("Media source").setItems(names.toArray(new String[0]),(d,i)->{if(!lock.locked){source=i==0?"":names.get(i);media=new JSONObject();artwork=null;artKey="";lastPoll=0;}}).create();popup.setOnDismissListener(d->{popup=null;lock.touch(SystemClock.elapsedRealtime());lastTouch=SystemClock.elapsedRealtime();});popup.show();}
    void orientation(){
        String mode=layout.optString("orientation","landscape");
        if(!mode.equals(appliedOrientation)){
            appliedOrientation=mode;
            a.setRequestedOrientation(mode.equals("portrait")?ActivityInfo.SCREEN_ORIENTATION_PORTRAIT:mode.equals("auto")?ActivityInfo.SCREEN_ORIENTATION_SENSOR:ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
        }
    }
    boolean isPortrait(){return a.getResources().getConfiguration().orientation==android.content.res.Configuration.ORIENTATION_PORTRAIT;}
    void arrangeHeader(){
        portrait=isPortrait();
        if(strip.getParent()!=null)((android.view.ViewGroup)strip.getParent()).removeView(strip);
        if(portrait)root.addView(strip,1,new LinearLayout.LayoutParams(-1,-2));
        else header.addView(strip,2,new LinearLayout.LayoutParams(0,-2,1));
    }
    void show(){
        oldOrientation=a.getRequestedOrientation();orientation();
        dialog=new Dialog(a,android.R.style.Theme_Material_NoActionBar_Fullscreen){
            @Override public boolean dispatchTouchEvent(MotionEvent e){
                long now=SystemClock.elapsedRealtime();lastTouch=now;lock.touch(now);if(dimmed)setDim(false);a.smart.state.touch(now);keepAwake(true);
                int action=e.getActionMasked();if(action==MotionEvent.ACTION_DOWN){touchDown=true;swallowGesture=lock.locked;cancelHold();
                    if(swallowGesture&&lock.beginHold(now,unlockHit(e),e.getPointerCount()==1))h.postDelayed(unlockTask,DisplayLockState.HOLD_MS);}
                if(swallowGesture||lock.locked){
                    if(action==MotionEvent.ACTION_MOVE&&!unlockHit(e)||action==MotionEvent.ACTION_POINTER_DOWN||e.getPointerCount()>1)cancelHold();
                    if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL){cancelHold();touchDown=false;swallowGesture=false;}
                    return true;
                }
                try{return super.dispatchTouchEvent(e);}finally{if(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL){touchDown=false;lock.touch(SystemClock.elapsedRealtime());}}
            }
            @Override public boolean dispatchKeyEvent(KeyEvent e){if(lock.locked){if(e.getKeyCode()==KeyEvent.KEYCODE_BACK&&e.getAction()==KeyEvent.ACTION_UP)Toast.makeText(a,"Hold unlock for 2 seconds",Toast.LENGTH_SHORT).show();return true;}return super.dispatchKeyEvent(e);}
            @Override public void onBackPressed(){if(lock.locked){Toast.makeText(a,"Hold unlock for 2 seconds",Toast.LENGTH_SHORT).show();return;}super.onBackPressed();}
            @Override public void onWindowFocusChanged(boolean focus){super.onWindowFocusChanged(focus);if(!focus){cancelHold();touchDown=false;swallowGesture=false;}else lock.touch(SystemClock.elapsedRealtime());}
        };
        root=a.vertical();root.setPadding(a.dp(8),a.dp(4),a.dp(8),a.dp(4));root.setBackgroundColor(0xff0b0d11);
        header=a.horizontal();root.addView(header);
        back=label("‹ DECK",12,0xffc4c7d0);back.setPadding(a.dp(8),a.dp(8),a.dp(12),a.dp(8));back.setOnClickListener(v->{if(!lock.locked)dialog.dismiss();});header.addView(back);
        connection=label("OFFLINE",10,0xff73d8b6);header.addView(connection,new LinearLayout.LayoutParams(0,-2,1));
        strip=new HorizontalScrollView(a);strip.setHorizontalScrollBarEnabled(false);tabs=a.horizontal();strip.addView(tabs);header.addView(strip,new LinearLayout.LayoutParams(0,-2,1));
        settingsButton=label("SETTINGS",11,0xffa3abbc);settingsButton.setGravity(Gravity.CENTER);settingsButton.setPadding(a.dp(8),a.dp(8),a.dp(8),a.dp(8));settingsButton.setMinHeight(a.dp(44));settingsButton.setOnClickListener(v->settings());header.addView(settingsButton);
        lockButton=label("LOCK",11,0xff73d8b6);lockButton.setGravity(Gravity.CENTER);lockButton.setPadding(a.dp(12),a.dp(6),a.dp(12),a.dp(6));lockButton.setMinHeight(a.dp(48));lockButton.setBackground(a.outline(0xff20242b,0xff363940,8));lockButton.setOnClickListener(v->{if(!lock.locked)setLocked(true);else Toast.makeText(a,"Hold for 2 seconds to unlock",Toast.LENGTH_SHORT).show();});header.addView(lockButton);
        ScrollView scroll=new ScrollView(a);scroll.setFillViewport(true);scroll.setVerticalScrollBarEnabled(false);body=a.vertical();scroll.addView(body,new ScrollView.LayoutParams(-1,-2));root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));arrangeHeader();rebuild();applyLock();
        dialog.setContentView(root);dialog.setOnDismissListener(d->{h.removeCallbacks(tick);cancelHold();if(popup!=null)popup.dismiss();persistLock();keepAwake(true);a.smart.state.touch(SystemClock.elapsedRealtime());io.shutdownNow();a.setRequestedOrientation(oldOrientation);});dialog.show();
        Window w=dialog.getWindow();if(w!=null){w.setLayout(-1,-1);w.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);w.getDecorView().setSystemUiVisibility(5894);}h.post(tick);
    }
    void rebuild(){
        JSONArray pages=layout.optJSONArray("pages");if(pages==null||pages.length()==0){layout=defaults();pages=layout.optJSONArray("pages");}
        page=Math.min(page,pages.length()-1);tabs.removeAllViews();for(int i=0;i<Math.min(8,pages.length());i++){final int index=i;JSONObject p=pages.optJSONObject(i);if(p==null)continue;TextView t=label(p.optString("name","Page"),12,i==page?0xff73d8b6:0xffa3abbc);t.setPadding(a.dp(10),a.dp(8),a.dp(10),a.dp(8));t.setOnClickListener(v->{if(!lock.locked){page=index;pagePending=false;rebuild();persistLock();}});tabs.addView(t);}
        body.removeAllViews();tiles.clear();JSONObject current=pages.optJSONObject(page);if(current==null)return;
        JSONArray widgets=portrait?current.optJSONArray("portrait_widgets"):null;if(widgets==null)widgets=current.optJSONArray("widgets");
        if(widgets!=null){CanvasGrid grid=new CanvasGrid();body.addView(grid,new LinearLayout.LayoutParams(-1,-1));for(int i=0;i<Math.min(16,widgets.length());i++){JSONObject item=widgets.optJSONObject(i);if(item==null)continue;Tile tile=new Tile(item,selectedPage()+"."+ (portrait?"P":"L")+"."+i);tiles.add(tile);grid.addView(tile.box);grid.positions.add(item);}return;}
        JSONArray rows=current.optJSONArray("rows");if(rows==null)return;
        for(int r=0;r<Math.min(3,rows.length());r++){JSONArray items=rows.optJSONArray(r);if(items==null)continue;LinearLayout row=a.horizontal();boolean hasMedia=false;for(int j=0;j<items.length();j++){JSONObject q=items.optJSONObject(j);if(q!=null&&q.optString("kind").equals("media"))hasMedia=true;}LinearLayout.LayoutParams rp=new LinearLayout.LayoutParams(-1,a.dp(hasMedia?140:100),1);rp.bottomMargin=a.dp(5);body.addView(row,rp);
            for(int i=0;i<Math.min(4,items.length());i++){JSONObject item=items.optJSONObject(i);if(item==null)continue;Tile tile=new Tile(item);tiles.add(tile);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-1,Math.max(1,Math.min(4,item.optInt("weight",1))));lp.setMargins(a.dp(3),0,a.dp(3),0);row.addView(tile.box,lp);}
        }
    }
    void poll(){
        if(loading||!a.ready||a.net==null)return;long g=a.gen;Net n=a.net;String chosen=source;loading=true;lastPoll=SystemClock.elapsedRealtime();
        io.execute(()->{JSONObject result=null;try{result=n.post("/desk/advanced",a.obj("source",chosen,"display_pro",true,"productivity",true),false);}catch(Net.HttpFailure e){if(e.status==404)try{result=n.post("/desk/display",new JSONObject(),true);}catch(Exception ignored){}}catch(Exception ignored){}final JSONObject response=result;
            h.post(()->{loading=false;if(a.suspended||!dialog.isShowing()||g!=a.gen||n!=a.net||!a.ready||!chosen.equals(source))return;if(response==null)return;lastGood=SystemClock.elapsedRealtime();
                inputAllowed=response.optBoolean("input_allowed",false);JSONObject cfg=response.optJSONObject("layout");
                if(cfg!=null&&cfg.optJSONArray("pages")!=null&&!cfg.toString().equals(layoutKey)){String previous=selectedPage();layout=cfg;layoutKey=cfg.toString();orientation();lastActive="";JSONArray pp=cfg.optJSONArray("pages");if(pagePending)restorePage(pp);else{String[] names=new String[pp.length()];for(int i=0;i<names.length;i++){JSONObject q=pp.optJSONObject(i);names[i]=q==null?"":q.optString("name");}page=DisplayLockState.findPage(previous,names,page);}rebuild();applyLock();persistLock();}
                weather=response.optJSONObject("weather");if(weather==null)weather=new JSONObject();media=response.optJSONObject("media");if(media==null)media=new JSONObject();mediaAt=SystemClock.elapsedRealtime();
                String encoded=media.optString("art","");if(!encoded.equals(artKey)){artKey=encoded;artwork=null;try{if(encoded.length()<150000){byte[] bytes=android.util.Base64.decode(encoded,android.util.Base64.DEFAULT);artwork=BitmapFactory.decodeByteArray(bytes,0,bytes.length);}}catch(Exception ignored){}}
            });});
    }
    final Runnable tick=new Runnable(){public void run(){if(dialog==null||!dialog.isShowing())return;if(a.suspended){h.postDelayed(this,1000);return;}long now=SystemClock.elapsedRealtime();
        if(seenGen!=a.gen){seenGen=a.gen;if(!identity().equals(deviceKey)){restoreDevice();page=0;layout=defaults();layoutKey="";orientation();rebuild();applyLock();}lastGood=0;lastActive="";source="";weather=new JSONObject();media=new JSONObject();artwork=null;artKey="";inputAllowed=false;lastPoll=0;}
        if(portrait!=isPortrait()){arrangeHeader();rebuild();applyLock();}
        boolean online=a.ready;connection.setText((online?"● ":"○ ")+a.pc+(online?" / CONNECTED":" / OFFLINE")+(a.intelligent.unread()>0?" / "+a.intelligent.unread()+" alerts":""));connection.setTextColor(online?0xff73d8b6:0xffa3abbc);
        if(!online||(lastGood>0&&now-lastGood>15000)){media=new JSONObject();weather=new JSONObject();artwork=null;artKey="";}
        if(online&&!a.intelligent.state.optBoolean("armed")&&a.intelligent.auto()&&!lock.locked&&!pagePending&&!touchDown&&!swallowGesture&&popup==null&&root.hasWindowFocus()&&now-lastTouch>=ContextState.QUIET&&!a.active.equals(lastActive)){lastActive=a.active;JSONArray pp=layout.optJSONArray("pages");if(pp!=null&&!lastActive.isEmpty())for(int i=0;i<pp.length();i++){JSONObject q=pp.optJSONObject(i);if(q!=null&&lastActive.equalsIgnoreCase(q.optString("match"))){page=i;rebuild();persistLock();break;}}}
        a.intelligent.applyDisplay(DeskDisplay.this,now);
        if(lock.shouldAutoLock(now,root.hasWindowFocus()&&!touchDown&&!swallowGesture&&popup==null&&!a.suspended))setLocked(true);
        boolean sleeping=a.smart.state.standby(a.smart.standby(),online,now);keepAwake(!sleeping);boolean oled=layout.optBoolean("oled",false);setDim(sleeping||a.intelligent.dim(DeskDisplay.this,now)||oled&&now-lastTouch>=1000L*layout.optInt("dim_seconds",120));
        int next=oled?(int)((now/60000)%5):-1;if(next!=shift){shift=next;body.setTranslationX(oled?a.dp(next-2):0);body.setTranslationY(oled?a.dp(2-next):0);}
        if(now-lastPoll>=3500)poll();
        for(Tile t:tiles)t.update(online?a.monitor:new JSONObject(),online);h.postDelayed(this,1000);
    }};
    void keepAwake(boolean on){Window w=dialog.getWindow();if(w==null)return;int flag=WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON;if(on){w.addFlags(flag);a.getWindow().addFlags(flag);}else{w.clearFlags(flag);a.getWindow().clearFlags(flag);}}
    void setDim(boolean on){if(dimmed==on)return;dimmed=on;Window w=dialog.getWindow();if(w!=null){WindowManager.LayoutParams lp=w.getAttributes();lp.screenBrightness=on?0.12f:-1f;w.setAttributes(lp);}}
    final class CanvasGrid extends android.view.ViewGroup {
        final ArrayList<JSONObject> positions=new ArrayList<>();
        CanvasGrid(){super(a);}
        protected void onMeasure(int ws,int hs){int w=MeasureSpec.getSize(ws),h=MeasureSpec.getSize(hs);if(h<=0||MeasureSpec.getMode(hs)==MeasureSpec.UNSPECIFIED)h=Math.max(a.dp(240),Math.max(root.getHeight(),a.getResources().getDisplayMetrics().heightPixels)-a.dp(42));setMeasuredDimension(w,h);
            for(int i=0;i<getChildCount();i++){JSONObject q=positions.get(i);getChildAt(i).measure(MeasureSpec.makeMeasureSpec(Math.max(1,w*q.optInt("w")/1000-a.dp(4)),MeasureSpec.EXACTLY),MeasureSpec.makeMeasureSpec(Math.max(1,h*q.optInt("h")/1000-a.dp(4)),MeasureSpec.EXACTLY));}}
        protected void onLayout(boolean changed,int l,int t,int r,int b){for(int i=0;i<getChildCount();i++){JSONObject q=positions.get(i);View v=getChildAt(i);int x=getWidth()*q.optInt("x")/1000+a.dp(2),y=getHeight()*q.optInt("y")/1000+a.dp(2);v.layout(x,y,x+v.getMeasuredWidth(),y+v.getMeasuredHeight());}}
    }
    String number(JSONObject m,String k,String unit){double n=m.optDouble(k,Double.NaN);return Double.isNaN(n)||n<0?"—":String.format(Locale.US,"%.1f%s",n,unit);}
    String speed(JSONObject m,String k){double n=m.optDouble(k,Double.NaN);return Double.isNaN(n)||n<0?"—":String.format(Locale.US,"%.1f Mb/s",n*8/1000000);}
    String time(double secs){int s=(int)Math.max(0,secs);return String.format(Locale.US,"%d:%02d",s/60,s%60);}
    final class Tile {
        final String kind;final int color;final LinearLayout box;
        TextView value,detail,heading,play,vol;ImageView art;SeekBar progress,seek;View graph;boolean timelineDrag;long timelineGen;String trackSource="",trackTitle="";double trackDuration;
        boolean dragging;long dragGen, sent=0;final ArrayList<TextView> keys=new ArrayList<>();
        StackState stack;Tile child;LinearLayout stackBody;TextView stackLabel,stackPrev,stackNext;JSONObject stackCfg;JSONArray stackItems;String stackKey;float stackX,stackY;
        Tile(JSONObject cfg){this(cfg,"");}
        Tile(JSONObject cfg,String slot){kind=cfg.optString("kind","cpu");int c=0xff73d8b6;try{c=Color.parseColor(cfg.optString("color"));}catch(Exception ignored){}color=c;box=card();
            if(cfg.has("background")){try{int bg=Color.parseColor(cfg.optString("background"));bg=(bg&0xffffff)|((Math.max(10,Math.min(100,cfg.optInt("opacity",100)))*255/100)<<24);android.graphics.drawable.GradientDrawable shape=new android.graphics.drawable.GradientDrawable();shape.setColor(bg);shape.setCornerRadius(a.dp(cfg.optInt("radius",12)));box.setBackground(shape);}catch(Exception ignored){}}
            
            JSONArray items=cfg.optJSONArray("stack");
            if(items!=null&&items.length()>=2&&items.length()<=6&&!slot.isEmpty()){
                stackItems=items;stackCfg=cfg;stackKey="stack."+deviceKey+"."+slot;
                String signature=items.toString();int saved=lock.remember&&signature.equals(lockPrefs.getString(stackKey+".items",""))?lockPrefs.getInt(stackKey,0):0;
                stack=new StackState(items.length(),cfg.optInt("interval"),saved,SystemClock.elapsedRealtime());
                LinearLayout bar=a.horizontal();box.addView(bar);stackPrev=label("‹",16,color);stackNext=label("›",16,color);stackLabel=label("",10,color);
                stackPrev.setGravity(Gravity.CENTER);stackNext.setGravity(Gravity.CENTER);stackLabel.setGravity(Gravity.CENTER);
                stackPrev.setContentDescription("Previous stacked widget");stackNext.setContentDescription("Next stacked widget");
                bar.addView(stackPrev,new LinearLayout.LayoutParams(a.dp(32),a.dp(28)));bar.addView(stackLabel,new LinearLayout.LayoutParams(0,a.dp(28),1));bar.addView(stackNext,new LinearLayout.LayoutParams(a.dp(32),a.dp(28)));
                stackPrev.setOnClickListener(v->stepStack(-1));stackNext.setOnClickListener(v->stepStack(1));
                stackLabel.setOnTouchListener((v,e)->{switch(e.getActionMasked()){
                    case MotionEvent.ACTION_DOWN:stackX=e.getX();stackY=e.getY();v.getParent().requestDisallowInterceptTouchEvent(true);return true;
                    case MotionEvent.ACTION_UP:float dx=e.getX()-stackX,dy=e.getY()-stackY;if(Math.abs(dx)>a.dp(24)&&Math.abs(dx)>Math.abs(dy))stepStack(dx<0?1:-1);return true;
                    case MotionEvent.ACTION_CANCEL:return true;default:return true;}});
                stackBody=a.vertical();box.addView(stackBody,new LinearLayout.LayoutParams(-1,0,1));rebuildStack();return;
            }
            if(kind.equals("clock")){heading=label("LOCAL TIME",10,color);box.addView(heading);value=label("--:--",48,Color.WHITE);box.addView(value,new LinearLayout.LayoutParams(-1,0,1));detail=label("",13,0xffc4c7d0);box.addView(detail);}
            else if(kind.equals("media")){
                LinearLayout track=a.horizontal();box.addView(track,new LinearLayout.LayoutParams(-1,0,1));art=new ImageView(a);art.setScaleType(ImageView.ScaleType.CENTER_CROP);art.setBackgroundColor(0xff292733);track.addView(art,new LinearLayout.LayoutParams(a.dp(50),a.dp(50)));LinearLayout info=a.vertical();info.setPadding(a.dp(8),0,0,0);track.addView(info,new LinearLayout.LayoutParams(0,-2,1));
                heading=label("NOW PLAYING",10,color);heading.setOnClickListener(v->chooseSource());info.addView(heading);value=label("Windows media",15,Color.WHITE);info.addView(value);detail=label("Waiting for session",10,0xffa3abbc);info.addView(detail);
                progress=new SeekBar(a);progress.setMax(1000);progress.setProgressTintList(ColorStateList.valueOf(color));box.addView(progress,new LinearLayout.LayoutParams(-1,a.dp(26)));progress.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onStartTrackingTouch(SeekBar b){timelineDrag=true;timelineGen=a.gen;trackSource=media.optString("source");trackTitle=media.optString("title");trackDuration=media.optDouble("duration",0);}public void onProgressChanged(SeekBar b,int x,boolean user){}public void onStopTrackingTouch(SeekBar b){timelineDrag=false;if(lock.allowControls()&&a.ready&&inputAllowed&&timelineGen==a.gen&&trackSource.equals(media.optString("source"))&&trackTitle.equals(media.optString("title"))&&trackDuration>0)a.send("/desk/media/action",a.obj("op","seek","source",trackSource,"title",trackTitle,"position",trackDuration*b.getProgress()/1000.0));}});
                LinearLayout buttons=a.horizontal();box.addView(buttons);for(String[] item:new String[][]{{"◀◀","MEDIA_PREV"},{"▶ / Ⅱ","MEDIA_PLAY"},{"▶▶","MEDIA_NEXT"}}){TextView b=label(item[0],16,Color.WHITE);b.setContentDescription(item[1]);b.setGravity(Gravity.CENTER);b.setPadding(0,a.dp(6),0,a.dp(6));b.setOnClickListener(v->key(item[1]));buttons.addView(b,new LinearLayout.LayoutParams(0,-2,1));keys.add(b);if(item[1].equals("MEDIA_PLAY"))play=b;}
                LinearLayout vr=a.horizontal();box.addView(vr);vol=label("VOL —",10,0xffc4c7d0);vr.addView(vol);seek=new SeekBar(a);seek.setMax(100);vr.addView(seek,new LinearLayout.LayoutParams(0,a.dp(28),1));seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onStartTrackingTouch(SeekBar b){dragging=true;dragGen=a.gen;}public void onProgressChanged(SeekBar b,int x,boolean user){if(user)vol.setText("VOL "+x+"%");}public void onStopTrackingTouch(SeekBar b){dragging=false;if(lock.allowControls()&&a.ready&&dragGen==a.gen){sent=SystemClock.elapsedRealtime();a.send("/volume",a.obj("target","master","value",b.getProgress()));}}});
            }else if(java.util.Arrays.asList("timer","checklist","note","dock","share").contains(kind)){
                String title=kind.equals("timer")?"FOCUS TIMER":kind.equals("checklist")?"CHECKLIST":kind.equals("note")?"QUICK NOTE":kind.equals("dock")?"APP DOCK":"QUICK SHARE";
                box.addView(label(title,11,color));value=label("—",22,Color.WHITE);box.addView(value,new LinearLayout.LayoutParams(-1,0,1));detail=label("",11,0xffa3abbc);box.addView(detail);
                TextView open=label("OPEN ›",12,color);open.setMinHeight(a.dp(32));open.setGravity(Gravity.CENTER);box.addView(open);keys.add(open);
                open.setOnClickListener(v->{if(!lock.allowControls())return;switch(kind){case "timer":a.productivity.openTimer(false);break;case "checklist":a.productivity.openTasks();break;case "note":a.productivity.openNote();break;case "dock":a.productivity.openDock();break;case "share":a.productivity.openShare();break;}});
            }else{box.addView(label(kind.toUpperCase(Locale.ROOT),11,color));value=label("—",25,Color.WHITE);box.addView(value);detail=label("",10,0xffa3abbc);box.addView(detail);if(!kind.equals("disk")&&!kind.equals("weather")&&!kind.equals("phone")){graph=new Spark(kind,color);box.addView(graph,new LinearLayout.LayoutParams(-1,0,1));}}
            if(cfg.has("font"))scaleText(box,Math.max(60,Math.min(150,cfg.optInt("font",100)))/100f);
        }
        void stepStack(int delta){
            if(!lock.allowControls()||stack==null)return;
            stack.step(delta,SystemClock.elapsedRealtime());rememberStack();rebuildStack();update(a.ready?a.monitor:new JSONObject(),a.ready);
        }
        void rememberStack(){if(lock.remember)lockPrefs.edit().putInt(stackKey,stack.index).putString(stackKey+".items",stackItems.toString()).apply();}
        void rebuildStack(){
            stackBody.removeAllViews();String k=stackItems.optString(stack.index,"cpu");
            stackLabel.setText(k.toUpperCase(Locale.ROOT)+"  "+(stack.index+1)+"/"+stack.count);
            try{JSONObject cfg=new JSONObject(stackCfg.toString());cfg.remove("stack");cfg.remove("interval");cfg.put("kind",k);child=new Tile(cfg);stackBody.addView(child.box,new LinearLayout.LayoutParams(-1,-1));}catch(Exception e){child=null;}
        }
        void scaleText(View v,float factor){if(v instanceof TextView){TextView t=(TextView)v;t.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX,t.getTextSize()*factor);}if(v instanceof android.view.ViewGroup){android.view.ViewGroup g=(android.view.ViewGroup)v;for(int i=0;i<g.getChildCount();i++)scaleText(g.getChildAt(i),factor);}}
        void update(JSONObject m,boolean online){
            if(stack!=null){
                long now=SystemClock.elapsedRealtime();
                stackPrev.setEnabled(lock.allowControls());stackNext.setEnabled(lock.allowControls());stackLabel.setEnabled(lock.allowControls());
                if(stack.due(now,lastTouch,touchDown||swallowGesture||popup!=null||a.suspended||!root.hasWindowFocus())){
                    stack.step(1,now);rememberStack();rebuildStack();
                }
                if(child!=null)child.update(m,online);return;
            }
            switch(kind){
                case "clock":Date now=new Date();value.setText(new java.text.SimpleDateFormat("HH:mm",Locale.getDefault()).format(now));detail.setText(new java.text.SimpleDateFormat("EEEE, dd MMMM",Locale.getDefault()).format(now));break;
                case "media":boolean live=online&&media.optString("status").equals("ready");String state=media.optString("status");double duration=media.optDouble("duration",0),position=media.optDouble("position",0);boolean playing=live&&media.optBoolean("playing");if(playing)position+=Math.max(0,SystemClock.elapsedRealtime()-mediaAt)/1000.0;if(duration>0)position=Math.min(position,duration);
                    heading.setText(live?media.optString("source","NOW PLAYING"):"NOW PLAYING");value.setText(live?media.optString("title","Media"):(online?"Windows media":"Offline"));detail.setText(live?media.optString("artist")+"  "+time(position)+" / "+(duration>0?time(duration):"—"):state.equals("denied")?"Metadata disabled":state.equals("idle")?"No active session":"Metadata unavailable");
                    art.setImageBitmap(live?artwork:null);progress.setEnabled(lock.allowControls()&&live&&inputAllowed&&duration>0&&media.optBoolean("seekable")&&layout.optInt("schema")==37);if(!timelineDrag)progress.setProgress(live&&duration>0?(int)(1000*position/duration):0);play.setText(playing?"Ⅱ":"▶ / Ⅱ");heading.setEnabled(lock.allowControls());for(TextView b:keys)b.setEnabled(lock.allowControls()&&online&&inputAllowed&&(live||source.isEmpty()));
                    JSONObject audio=m.optJSONObject("audio");int v=audio==null?-1:audio.optInt("master",-1);seek.setEnabled(lock.allowControls()&&online&&v>=0);if(!dragging&&SystemClock.elapsedRealtime()-sent>2500){vol.setText(v<0?"VOL —":"VOL "+v+"%");if(v>=0)seek.setProgress(v);}break;
                case "timer":value.setText(a.productivity.clock());detail.setText(a.productivity.timerStatus());for(TextView k:keys)k.setEnabled(lock.allowControls());break;
                case "checklist":value.setText(a.productivity.count());detail.setText("Tasks completed");for(TextView k:keys)k.setEnabled(lock.allowControls());break;
                case "note":value.setText(a.productivity.note().isEmpty()?"Empty":a.productivity.note());detail.setText("Local note");for(TextView k:keys)k.setEnabled(lock.allowControls());break;
                case "dock":case "share":value.setText(online?"READY":"OFFLINE");detail.setText(kind.equals("dock")?"Running windows":"Text transfer");for(TextView k:keys)k.setEnabled(lock.allowControls()&&online);break;
                case "cpu":value.setText(number(m,"cpu","%"));detail.setText("Processor load");break;
                case "gpu":value.setText(number(m,"gpu","%"));detail.setText(number(m,"gpu_temp_c"," °C"));break;
                case "ram":value.setText(number(m,"ram_used_gb"," GB"));detail.setText("of "+number(m,"ram_total_gb"," GB"));break;
                case "network":value.setText(speed(m,"network_rx_bps"));detail.setText("TX "+speed(m,"network_tx_bps"));break;
                case "phone":JSONObject b=a.smart.battery();value.setText(b==null?"—":b.optInt("level")+"%");detail.setText(b==null?"Battery unavailable":(b.optBoolean("charging")?"Charging":"On battery")+" / "+(b.isNull("temperature")?"—":b.optString("temperature")+" °C"));break;
                case "disk":value.setText(number(m,"disk","%"));detail.setText("Disk usage");break;
                case "weather":boolean valid=weather.optString("status").equals("ready");value.setText(valid?String.format(Locale.US,"%.1f °C",weather.optDouble("temperature")):"—");detail.setText(valid?weather.optString("label")+" / "+weather.optString("description")+" / Open-Meteo":weather.optString("status","Offline"));break;
            }if(graph!=null)graph.invalidate();
        }
    }
    final class Spark extends View {
        final int index,color;final Paint p=new Paint(3);
        Spark(String k,int c){super(a);index=k.equals("gpu")?2:k.equals("ram")?1:k.equals("network")?3:0;color=c;}
        protected void onDraw(Canvas c){if(!a.ready)return;ArrayList<float[]> rows=new ArrayList<>(a.samples);if(rows.size()<2)return;float max=100;if(index==3){max=1;for(float[] r:rows)max=Math.max(max,r[index]);}Path line=new Path();boolean started=false;for(int i=0;i<rows.size();i++){float v=rows.get(i)[index];if(v<0||Float.isNaN(v)){started=false;continue;}float x=i*(getWidth()-2f)/(rows.size()-1)+1,y=getHeight()-2-Math.max(0,Math.min(1,v/max))*Math.max(0,getHeight()-4);if(!started){line.moveTo(x,y);started=true;}else line.lineTo(x,y);}p.setColor(color);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(a.dp(1.5f));c.drawPath(line,p);}
    }
}
