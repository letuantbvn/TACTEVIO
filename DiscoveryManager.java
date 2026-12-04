package vn.streamdesk.remote;
import android.content.Context;
import android.net.nsd.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;
/** LAN discovery candidates are untrusted until TLS pin verification. */
final class DiscoveryManager {
    static final class Endpoint {
        final String host,name,id;final int port;
        Endpoint(String h,int p,String n,String i){host=h;port=p;name=n;id=i;}
        public String toString(){return name+" • "+host+":"+port;}
    }
    static List<Endpoint> scan(Context context){
        ConcurrentHashMap<String,Endpoint> found=new ConcurrentHashMap<>();
        NsdManager manager=(NsdManager)context.getSystemService(Context.NSD_SERVICE);
        ConcurrentLinkedQueue<NsdServiceInfo> pending=new ConcurrentLinkedQueue<>();
        java.util.concurrent.atomic.AtomicBoolean resolving=new java.util.concurrent.atomic.AtomicBoolean(false),closed=new java.util.concurrent.atomic.AtomicBoolean(false);
        Runnable resolve=new Runnable(){public void run(){
            if(manager==null||closed.get()||!resolving.compareAndSet(false,true))return;
            NsdServiceInfo info=pending.poll();if(info==null){resolving.set(false);return;}
            try{manager.resolveService(info,new NsdManager.ResolveListener(){
                public void onResolveFailed(NsdServiceInfo i,int e){resolving.set(false);}
                public void onServiceResolved(NsdServiceInfo i){try{String h=i.getHost().getHostAddress();int p=i.getPort();if(i.getHost() instanceof Inet4Address&&p>0&&p<=65535){Map<String,byte[]> attrs=i.getAttributes();String id=attrs.containsKey("id")?new String(attrs.get("id"),java.nio.charset.StandardCharsets.UTF_8):"";String name=attrs.containsKey("name")?new String(attrs.get("name"),java.nio.charset.StandardCharsets.UTF_8):i.getServiceName();found.put(h+":"+p,new Endpoint(h,p,name,id));}}catch(Exception ignored){}finally{resolving.set(false);}}
            });}catch(Exception e){resolving.set(false);}
        }};
        NsdManager.DiscoveryListener listener=new NsdManager.DiscoveryListener(){
            public void onDiscoveryStarted(String t){}public void onDiscoveryStopped(String t){}
            public void onStartDiscoveryFailed(String t,int e){}public void onStopDiscoveryFailed(String t,int e){}
            public void onServiceFound(NsdServiceInfo i){if(!closed.get()&&pending.size()<32){pending.add(i);resolve.run();}}
            public void onServiceLost(NsdServiceInfo i){}
        };
        boolean started=false;
        try{if(manager!=null){manager.discoverServices("_streamdesk._tcp.",NsdManager.PROTOCOL_DNS_SD,listener);started=true;}}catch(Exception ignored){}
        try{for(Endpoint e:Net.discoverEndpoints())found.putIfAbsent(e.host+":"+e.port,e);}catch(Exception ignored){}
        long end=android.os.SystemClock.elapsedRealtime()+500;
        while(android.os.SystemClock.elapsedRealtime()<end){resolve.run();try{Thread.sleep(50);}catch(InterruptedException e){break;}}
        closed.set(true);if(started)try{manager.stopServiceDiscovery(listener);}catch(Exception ignored){}
        ArrayList<Endpoint> result=new ArrayList<>(found.values());Collections.sort(result,(a,b)->a.name.compareToIgnoreCase(b.name));return result;
    }
}
