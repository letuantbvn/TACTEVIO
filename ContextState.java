package vn.streamdesk.remote;
/** Applies each context activation once per server epoch; waits for safe UI. */
final class ContextState {
    static final long QUIET=15000;
    String epoch="";final java.util.LinkedHashSet<String> seen=new java.util.LinkedHashSet<>();
    void reset(String epoch){this.epoch=epoch;seen.clear();}
    boolean canApply(String epoch,String activation,long now,long touch,boolean safe){
        if(!this.epoch.equals(epoch))reset(epoch);
        return !activation.isEmpty()&&!seen.contains(activation)&&safe&&now-touch>=QUIET;
    }
    void applied(String activation){seen.add(activation);while(seen.size()>128)seen.remove(seen.iterator().next());}
}
