"""Fixed application operations with durable HTTP mutation receipts."""
from threading import Lock
from ..ipc import CommandReceipts, IPCError, OperatorClient


class MeetingGateway:
    def __init__(self,client,receipt_path):
        self.client=client
        self.receipts=None if isinstance(client,OperatorClient) else CommandReceipts(receipt_path)
        self.lock=Lock()

    def read(self,method,*args):
        return getattr(self.client,method)(*args)

    def mutate(self,command_id,method,*args):
        if isinstance(self.client,OperatorClient):
            return self.client.call_command(method,args,'web:'+command_id)
        with self.lock:
            result=self.receipts.execute('web:'+command_id,[method,args],lambda:getattr(self.client,method)(*args))
        if not result['ok']:
            raise IPCError(result['error']+': '+result.get('detail',''),confirmed=True)
        return result['result']
