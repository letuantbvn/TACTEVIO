package vn.streamdesk.remote;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import org.json.*;
import java.nio.charset.StandardCharsets;
final class DeviceVault {
    static final String ALIAS="streamdesk_devices_v22";
    final SharedPreferences prefs;
    DeviceVault(SharedPreferences p){prefs=p;}
    javax.crypto.SecretKey key()throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
        if(!ks.containsAlias(ALIAS)){KeyGenerator g=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());g.generateKey();}
        return (javax.crypto.SecretKey)ks.getKey(ALIAS,null);
    }
    synchronized JSONArray read()throws Exception{
        String v=prefs.getString("vault","");
        if(v.isEmpty()){
            JSONArray a=new JSONArray();String h=prefs.getString("pro_host",""),p=prefs.getString("pro_pin",""),t=prefs.getString("pro_token","");
            if(!h.isEmpty()&&!p.isEmpty()&&!t.isEmpty()){JSONObject o=new JSONObject();o.put("host",h);o.put("pin",p);o.put("token",t);o.put("name",h);a.put(o);write(a);}
            return a;
        }
        String[] parts=v.split(":");Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(parts[0],0)));
        return new JSONArray(new String(c.doFinal(Base64.decode(parts[1],0)),StandardCharsets.UTF_8));
    }
    synchronized void write(JSONArray a)throws Exception{
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,key());String v=Base64.encodeToString(c.getIV(),2)+":"+Base64.encodeToString(c.doFinal(a.toString().getBytes(StandardCharsets.UTF_8)),2);
        if(!prefs.edit().putString("vault",v).remove("pro_host").remove("pro_pin").remove("pro_token").commit())throw new java.io.IOException("Vault write failed");
    }
    synchronized void put(String h,String p,String t,String name)throws Exception{put(h,8765,p,t,name,"");}
    synchronized void put(String h,int port,String p,String t,String name,String id)throws Exception{
        JSONArray a=read(),b=new JSONArray();JSONObject o=null;for(int i=0;i<a.length();i++){JSONObject q=a.getJSONObject(i);if(q.getString("pin").equals(p))o=q;else b.put(q);}
        if(o==null){o=new JSONObject();o.put("name",name);o.put("favorite",false);}
        if(!"127.0.0.1".equals(h)){o.put("lan_host",h);o.put("lan_port",port);}else if(!o.has("lan_host")&&o.has("host")&&!"127.0.0.1".equals(o.optString("host"))){o.put("lan_host",o.optString("host"));o.put("lan_port",o.optInt("port",8765));}
        if(("127.0.0.1".equals(h)&&port==Net.USB_PORT)||("127.0.0.1".equals(o.optString("host"))&&o.optInt("port")==Net.USB_PORT))o.put("usb_verified",true);
        o.put("host",h);o.put("port",port);o.put("pin",p);o.put("token",t);if(!id.isEmpty())o.put("server_id",id);o.put("last_seen",System.currentTimeMillis());b.put(o);write(b);prefs.edit().putString("selected_pin",p).apply();
    }
    synchronized void edit(String pin,String name,Boolean favorite,boolean remove)throws Exception{
        JSONArray a=read(),b=new JSONArray();for(int i=0;i<a.length();i++){JSONObject q=a.getJSONObject(i);if(pin.equals(q.getString("pin"))){if(remove)continue;if(name!=null)q.put("name",name);if(favorite!=null)q.put("favorite",favorite);}b.put(q);}write(b);
        if(remove&&pin.equals(prefs.getString("selected_pin","")))prefs.edit().remove("selected_pin").apply();
    }
    // Keep selected PC, alias, favorites and credentials unchanged during fleet recovery.
    synchronized boolean updateFleetEndpoint(String pin,String token,String id,String host,int port)throws Exception{
        if(id.isEmpty()||port<1||port>65535)return false;
        JSONArray rows=read();for(int i=0;i<rows.length();i++){JSONObject r=rows.getJSONObject(i);
            if(pin.equals(r.optString("pin"))&&token.equals(r.optString("token"))&&id.equals(r.optString("server_id"))){
                r.put("lan_host",host);r.put("lan_port",port);if(!"127.0.0.1".equals(r.optString("host"))){r.put("host",host);r.put("port",port);}r.put("last_seen",System.currentTimeMillis());write(rows);return true;
            }
        }return false;
    }
    synchronized JSONObject selected()throws Exception{
        JSONArray a=read();String p=prefs.getString("selected_pin","");for(int i=0;i<a.length();i++)if(p.equals(a.getJSONObject(i).getString("pin")))return a.getJSONObject(i);return a.optJSONObject(0);
    }
}
