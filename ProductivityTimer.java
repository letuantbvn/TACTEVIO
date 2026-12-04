package vn.streamdesk.remote;
final class ProductivityTimer {
    static final long MAX=86400000L;
    long duration=1500000,base=1500000,anchor;
    boolean running=false,stopwatch=false;
    long value(long now){long dt=running?Math.max(0,now-anchor):0;return stopwatch?Math.min(MAX,base+dt):Math.max(0,base-dt);}
    boolean finished(long now){return running&&(stopwatch?value(now)>=MAX:value(now)==0);}
    void preset(long ms,boolean watch,long now){duration=Math.max(1000,Math.min(MAX,ms));stopwatch=watch;base=watch?0:duration;running=false;anchor=now;}
    void toggle(long now){if(running){base=value(now);running=false;}else{if(!stopwatch&&base==0)base=duration;if(stopwatch&&base>=MAX)base=0;anchor=now;running=true;}}
    void reset(long now){preset(duration,stopwatch,now);}
    boolean tick(long now){if(!finished(now))return false;base=value(now);running=false;return true;}
    static String format(long ms){long s=(Math.max(0,ms)+999)/1000;return String.format(java.util.Locale.ROOT,"%02d:%02d:%02d",s/3600,s/60%60,s%60);}
}
