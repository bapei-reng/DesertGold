import socket, json
class Expedition:
    def __init__(self):
        self.sock = socket.create_connection(('127.0.0.1',17535),timeout=5)
        self.reader = self.sock.makefile('rb')
    def act(self, action='state', **params):
        self.sock.sendall((json.dumps(dict(action=action,**params))+'\n').encode())
        reply=json.loads(self.reader.readline())
        if not reply['ok']:
            raise ValueError(reply['state']['legal'])
        return reply['state']
    def close(self):
        self.reader.close()
        self.sock.close()
if __name__=='__main__':
    agent=Expedition()
    print(json.dumps(agent.act(),ensure_ascii=False,indent=2))
    agent.close()
