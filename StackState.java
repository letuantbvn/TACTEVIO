package vn.streamdesk.remote;

final class StackState {
    final int count,interval;
    int index;long changed;
    StackState(int count,int interval,int saved,long now){
        this.count=Math.max(2,Math.min(6,count));
        this.interval=interval>=10&&interval<=60?interval:0;
        index=saved>=0&&saved<this.count?saved:0;changed=now;
    }
    void step(int delta,long now){index=(index+delta+count)%count;changed=now;}
    boolean due(long now,long lastTouch,boolean busy){
        return interval>0&&!busy&&now-Math.max(changed,lastTouch)>=interval*1000L;
    }
}
