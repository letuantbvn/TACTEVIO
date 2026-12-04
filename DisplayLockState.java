package vn.streamdesk.remote;

/** Pure state machine; times are monotonic milliseconds. Not a security lock. */
final class DisplayLockState {
    static final long HOLD_MS=2000;
    static final int DEFAULT_DELAY=30;
    static final boolean DEFAULT_CLEAN=true,DEFAULT_REMEMBER=true;
    int delay=DEFAULT_DELAY;
    boolean clean=DEFAULT_CLEAN,remember=DEFAULT_REMEMBER,locked=false;
    private long holdAt=-1;
    long lastTouch;
    DisplayLockState(long now){lastTouch=now;}
    static int validDelay(int seconds){return seconds==0||seconds==15||seconds==30||seconds==60||seconds==300?seconds:DEFAULT_DELAY;}
    void touch(long now){lastTouch=now;}
    void setLocked(boolean value,long now){locked=value;holdAt=-1;touch(now);}
    boolean shouldAutoLock(long now,boolean eligible){return !locked&&delay>0&&eligible&&now-lastTouch>=1000L*delay;}
    boolean beginHold(long now,boolean inside,boolean single){holdAt=locked&&inside&&single?now:-1;return holdAt>=0;}
    void cancelHold(){holdAt=-1;}
    boolean finishHold(long now){if(!locked||holdAt<0||now-holdAt<HOLD_MS)return false;setLocked(false,now);return true;}
    boolean allowControls(){return !locked;}
    boolean hideNavigation(){return locked&&clean;}
    static int findPage(String saved,String[] names,int fallback){
        if(saved!=null&&!saved.isEmpty())for(int i=0;i<names.length;i++)if(saved.equals(names[i]))return i;
        return Math.max(0,Math.min(fallback,Math.max(0,names.length-1)));
    }
}
