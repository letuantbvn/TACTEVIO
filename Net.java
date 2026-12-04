package vn.streamdesk.remote;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.*;
import java.util.*;
import javax.net.ssl.*;
import org.json.*;

final class Net {
    static final int USB_PORT=18765;
    final String host,pin,token;final int port;
    boolean isUsb(){return "127.0.0.1".equals(host)&&port==USB_PORT;}
    static class HttpFailure extends IOException {final int status;HttpFailure(int s,String m){super(m);status=s;}}
    final SSLSocketFactory factory;
    Net(String host,String pin,String token)throws Exception {this(host,8765,pin,token);}
    Net(String host,int port,String pin,String token)throws Exception {
        if(port<1||port>65535)throw new IllegalArgumentException("Invalid port");this.host=host;this.port=port;this.pin=pin;this.token=token;
        SSLContext context=SSLContext.getInstance("TLS");
        context.init(null,new TrustManager[]{new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] c,String a)throws CertificateException{throw new CertificateException("Client trust not supported");}
            public void checkServerTrusted(X509Certificate[] c,String a)throws CertificateException{
                if(c==null||c.length==0)throw new CertificateException("No certificate");
                c[0].checkValidity();
                try{String h=hex(MessageDigest.getInstance("SHA-256").digest(c[0].getEncoded()));if(!MessageDigest.isEqual(h.getBytes(StandardCharsets.US_ASCII),pin.getBytes(StandardCharsets.US_ASCII)))throw new CertificateException("PC certificate mismatch");}
                catch(GeneralSecurityException e){throw new CertificateException(e);}
            }
        }},new SecureRandom());factory=context.getSocketFactory();
    }
    static String hex(byte[] data){StringBuilder b=new StringBuilder();for(byte v:data)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
    JSONObject postFleet()throws Exception{return post("/fleet/metrics",new JSONObject(),true);}
    JSONObject post(String path,JSONObject obj)throws Exception{return post(path,obj,false);}
    JSONObject post(String path,JSONObject obj,boolean fleet)throws Exception{
        HttpsURLConnection c=(HttpsURLConnection)new URL("https://"+host+":"+port+path).openConnection(Proxy.NO_PROXY);
        c.setSSLSocketFactory(factory);
        // Host identity is the out-of-band SHA256 certificate pin, not a DNS name.
        c.setHostnameVerifier((h,s)->h.equals(host));
        try{c.setRequestMethod("POST");c.setConnectTimeout(3500);c.setReadTimeout(fleet?3500:30000);c.setInstanceFollowRedirects(false);c.setDoOutput(true);
            c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Content-Type","application/json");
            byte[] data=obj.toString().getBytes(StandardCharsets.UTF_8);c.setFixedLengthStreamingMode(data.length);
            try(OutputStream out=c.getOutputStream()){out.write(data);}
            int status=c.getResponseCode();InputStream in=status==200?c.getInputStream():c.getErrorStream();
            if(in==null)throw new HttpFailure(status,"HTTP "+status);
            ByteArrayOutputStream b=new ByteArrayOutputStream();try(InputStream stream=in){byte[] buf=new byte[4096];int n;while((n=stream.read(buf))!=-1){if(b.size()+n>(fleet?65536:12000000))throw new IOException("Response too large");b.write(buf,0,n);}}
            JSONObject r=new JSONObject(new String(b.toByteArray(),StandardCharsets.UTF_8));
            if(status!=200)throw new HttpFailure(status,r.optString("error","HTTP "+status));return r;
        }finally{c.disconnect();}
    }
    interface Receiver{void receive(JSONObject obj);}
    interface SocketReady{void opened(SSLSocket socket);}
    void events(Receiver receiver,SocketReady ready)throws Exception{
        try(SSLSocket s=(SSLSocket)factory.createSocket()){
            ready.opened(s);s.connect(new InetSocketAddress(host,port),3500);s.setSoTimeout(15000);s.startHandshake();
            byte[] nonce=new byte[16];new SecureRandom().nextBytes(nonce);
            String k=android.util.Base64.encodeToString(nonce,android.util.Base64.NO_WRAP);
            String req="GET /events HTTP/1.1\r\nHost: "+host+":"+port+"\r\nX-StreamDesk-Protocol: 24\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: "+k+"\r\nAuthorization: Bearer "+token+"\r\n\r\n";
            s.getOutputStream().write(req.getBytes(StandardCharsets.US_ASCII));s.getOutputStream().flush();
            DataInputStream in=new DataInputStream(new BufferedInputStream(s.getInputStream()));
            String first=line(in);if(!first.contains(" 101 ")){String[] fields=first.split(" ");throw new HttpFailure(fields.length>1?Integer.parseInt(fields[1]):0,"WebSocket rejected");}
            String expected=android.util.Base64.encodeToString(MessageDigest.getInstance("SHA-1").digest((k+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").getBytes(StandardCharsets.US_ASCII)),android.util.Base64.NO_WRAP);
            boolean ok=false;for(int i=0;i<40;i++){String l=line(in);if(l.isEmpty())break;if(l.toLowerCase(Locale.ROOT).startsWith("sec-websocket-accept:"))ok=expected.equals(l.substring(l.indexOf(':')+1).trim());}
            if(!ok)throw new IOException("Invalid WebSocket handshake");
            ByteArrayOutputStream message=new ByteArrayOutputStream();boolean fragmented=false;
            while(!s.isClosed()){
                int op=in.readUnsignedByte(),len=in.readUnsignedByte();if((len&128)!=0)throw new IOException("Masked server frame");
                long n=len&127;if(n==126)n=in.readUnsignedShort();else if(n==127)n=in.readLong();
                if(n<0||n>12000000)throw new IOException("Invalid frame");
                byte[] data=new byte[(int)n];in.readFully(data);
                int opcode=op&15;boolean fin=(op&128)!=0;if((op&112)!=0)throw new IOException("Unsupported frame flags");
                if(opcode>=8&&(!fin||n>125))throw new IOException("Invalid control frame");
                if(opcode==8){try{control(s,8,data);}catch(IOException ignored){}return;}
                if(opcode==9){control(s,10,data);continue;}if(opcode==10)continue;
                if(opcode==1&&!fragmented){message.reset();message.write(data);fragmented=!fin;}
                else if(opcode==0&&fragmented){if(message.size()+data.length>12000000)throw new IOException("Message too large");message.write(data);fragmented=!fin;}
                else throw new IOException("Unexpected frame");
                if(fin){receiver.receive(new JSONObject(new String(message.toByteArray(),StandardCharsets.UTF_8)));message.reset();}
            }
        }
    }
    static void control(SSLSocket s,int op,byte[] data)throws IOException{
        byte[] mask=new byte[4];new SecureRandom().nextBytes(mask);OutputStream out=s.getOutputStream();out.write(128|op);out.write(128|data.length);out.write(mask);for(int i=0;i<data.length;i++)out.write(data[i]^mask[i%4]);out.flush();
    }
    static String line(DataInputStream in)throws IOException{
        ByteArrayOutputStream out=new ByteArrayOutputStream();for(int i=0;i<8192;i++){int b=in.readUnsignedByte();if(b==10)return out.toString("US-ASCII").trim();if(b!=13)out.write(b);}throw new IOException("Header too long");
    }
    static List<DiscoveryManager.Endpoint> discoverEndpoints()throws Exception{
        Map<String,DiscoveryManager.Endpoint> found=new LinkedHashMap<>();
        try(DatagramSocket s=new DatagramSocket()){s.setBroadcast(true);s.setSoTimeout(500);
            byte[] data="STREAMDESK_DISCOVER_V2".getBytes(StandardCharsets.US_ASCII);
            Set<InetAddress> targets=new HashSet<>();targets.add(InetAddress.getByName("255.255.255.255"));
            for(NetworkInterface ni:Collections.list(NetworkInterface.getNetworkInterfaces()))for(InterfaceAddress ia:ni.getInterfaceAddresses())if(ia.getBroadcast()!=null)targets.add(ia.getBroadcast());
            for(InetAddress addr:targets)try{s.send(new DatagramPacket(data,data.length,addr,8767));}catch(IOException ignored){}
            long end=System.currentTimeMillis()+2000;
            while(System.currentTimeMillis()<end)try{byte[] buf=new byte[512];DatagramPacket p=new DatagramPacket(buf,buf.length);s.receive(p);JSONObject j=new JSONObject(new String(buf,0,p.getLength(),StandardCharsets.UTF_8));String h=p.getAddress().getHostAddress();int port=j.optInt("port",8765);if(port>0&&port<=65535&&found.size()<64)found.put(h+":"+port,new DiscoveryManager.Endpoint(h,port,j.optString("name","PC"),j.optString("server_id")));}catch(SocketTimeoutException|JSONException ignored){}
        }
        return new ArrayList<>(found.values());
    }
}
