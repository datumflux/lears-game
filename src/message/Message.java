// Message.java
package message;

import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public class Message {
    private final MessageType type;
    private final UUID senderId;
    private final long timestamp;
    private final ConcurrentHashMap<String, Object> data;
    
    public Message(MessageType type, UUID senderId) {
        this.type = type;
        this.senderId = senderId;
        this.timestamp = System.currentTimeMillis();
        this.data = new ConcurrentHashMap<>();
    }
    
    public void put(String key, Object value) {
        data.put(key, value);
    }
    
    public Object get(String key) {
        return data.get(key);
    }
    
    public int getInt(String key) {
        return (Integer) data.get(key);
    }
    
    public MessageType getType() { return type; }
    public UUID getSenderId() { return senderId; }
    public long getTimestamp() { return timestamp; }
}

