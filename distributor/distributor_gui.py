"""Desktop distributor. All connection fields live only in Tk/Python memory."""
from pathlib import Path
import argparse
import getpass
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from deploy_core import Connection, Distributor, DeploymentError

ROOT = Path(__file__).resolve().parent


class App:
    def __init__(self, window):
        self.window = window
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.running = False
        self.installing = False
        self.close_pending = False
        self.connections = []
        window.title('淮北人工智能实训平台 · 一键分发')
        window.geometry('850x710')
        window.minsize(760, 630)
        window.protocol('WM_DELETE_WINDOW', self.close)
        window.report_callback_exception = self.callback_error
        style = ttk.Style(window)
        style.theme_use('clam')
        style.configure('Title.TLabel', font=('Microsoft YaHei UI', 17, 'bold'))
        style.configure('TLabel', font=('Microsoft YaHei UI', 10))
        style.configure('TButton', padding=7)
        main = ttk.Frame(window, padding=20)
        main.pack(fill='both', expand=True)
        ttk.Label(main, text='软件平台一键分发', style='Title.TLabel').pack(anchor='w')
        ttk.Label(main, text='一键安装：平台 + 修改版 SDK + 系统命令包装。连接信息仅存内存。').pack(anchor='w', pady=(6, 16))
        form = ttk.LabelFrame(main, text='目标设备', padding=12)
        form.pack(fill='x')
        ttk.Label(form, text='目标 IP').grid(row=0, column=0, sticky='nw', pady=4)
        self.hosts = tk.Text(form, height=2, width=55, font=('Consolas', 11), undo=False)
        self.hosts.grid(row=0, column=1, columnspan=3, sticky='ew', padx=10)
        ttk.Label(form, text='支持多台：每行一个 IP，或用逗号分隔。').grid(row=1, column=1, columnspan=3, sticky='w', padx=10)
        ttk.Label(form, text='SSH 账号').grid(row=2, column=0, sticky='w', pady=10)
        self.username = ttk.Entry(form, width=25)
        self.username.grid(row=2, column=1, sticky='ew', padx=10)
        ttk.Label(form, text='SSH 端口').grid(row=2, column=2, sticky='e')
        self.port = ttk.Entry(form, width=8)
        self.port.insert(0, '22')
        self.port.grid(row=2, column=3, sticky='w', padx=10)
        ttk.Label(form, text='SSH / sudo 密码').grid(row=3, column=0, sticky='w')
        self.password = ttk.Entry(form, show='●', width=30)
        self.password.grid(row=3, column=1, columnspan=3, sticky='ew', padx=10)
        form.columnconfigure(1, weight=1)
        self.prerequisites = tk.BooleanVar(value=True)
        ttk.Checkbutton(main, text='自动补齐缺少的系统组件（仅缺少时联网安装）', variable=self.prerequisites).pack(anchor='w', pady=(12, 3))
        self.release_text = ttk.Label(main, text=self.release_description())
        self.release_text.pack(anchor='w', pady=(0, 10))
        actions = ttk.Frame(main)
        actions.pack(fill='x', pady=(0, 12))
        self.check_button = ttk.Button(actions, text='检查连接与兼容性', command=lambda: self.start(False))
        self.check_button.pack(side='left')
        self.install_button = ttk.Button(actions, text='分发并安装平台', command=lambda: self.start(True))
        self.install_button.pack(side='left', padx=10)
        self.stop_button = ttk.Button(actions, text='停止后续设备', command=self.request_stop, state='disabled')
        self.stop_button.pack(side='left')
        self.clear_button = ttk.Button(actions, text='清除内存中的连接信息', command=self.clear)
        self.clear_button.pack(side='right')
        self.table = ttk.Treeview(main, columns=('id', 'host', 'user', 'status'), show='headings', height=4)
        for name, label, width in [('id', '序号', 45), ('host', '目标 IP（仅内存）', 170), ('user', '账号（仅内存）', 120), ('status', '状态', 270)]:
            self.table.heading(name, text=label)
            self.table.column(name, width=width, anchor='w')
        self.table.pack(fill='x')
        self.log = tk.Text(main, height=10, wrap='word', state='disabled', undo=False, font=('Microsoft YaHei UI', 9))
        self.log.pack(fill='both', expand=True, pady=(10, 0))
        self.status = ttk.Label(main, text='准备就绪。安装会短暂重启目标设备上的课程服务。')
        self.status.pack(anchor='w', pady=(8, 0))
        self.timer = window.after(100, self.poll)

    @staticmethod
    def release_description():
        try:
            release = json.loads((ROOT/'release/manifest.json').read_text(encoding='utf-8'))
            return f"发布版本：{release['release']}  ·  Ubuntu 22.04 / Jetson R36 / TensorRT 10.3.0  ·  {release['bytes']/1024**3:.2f} GiB"
        except (OSError, ValueError, KeyError):
            return '发布包尚未准备完成；可先检查设备连接。'

    def callback_error(self, *_):
        messagebox.showerror('界面错误', '操作未完成。连接信息不会写入错误文件，请重新启动分发工具。', parent=self.window)

    def clear(self):
        if self.running:
            return
        for connection in self.connections:
            connection.forget()
        self.connections.clear()
        self.hosts.delete('1.0', 'end')
        self.username.delete(0, 'end')
        self.password.delete(0, 'end')
        for row in self.table.get_children():
            self.table.delete(row)

    def start(self, install):
        if self.running:
            return
        try:
            hosts = self.hosts.get('1.0', 'end').replace(',', '\n').replace('，', '\n').split()
            if not hosts:
                raise ValueError('请填写至少一个目标 IP')
            port = int(self.port.get())
            self.connections = [Connection(host, self.username.get().strip(), self.password.get(), port) for host in dict.fromkeys(hosts)]
            for connection in self.connections:
                connection.validate()
        except ValueError:
            messagebox.showerror('请检查输入', '请填写有效 IP、账号、密码及 SSH 端口。', parent=self.window)
            for connection in self.connections:
                connection.forget()
            self.connections.clear()
            return
        for row in self.table.get_children():
            self.table.delete(row)
        for number, connection in enumerate(self.connections, 1):
            self.table.insert('', 'end', iid=str(number), values=(number, connection.host, connection.username, '等待'))
        self.cancel.clear()
        self.running = True
        self.installing = False
        self.check_button.configure(state='disabled')
        self.install_button.configure(state='disabled')
        self.clear_button.configure(state='disabled')
        self.stop_button.configure(state='normal')
        for entry in (self.username, self.password, self.port):
            entry.configure(state='disabled')
        self.hosts.configure(state='disabled')
        self.status.configure(text='分发期间请保持网络连接；当前设备安装结束后才会停止。')
        threading.Thread(target=self.worker, args=(install, self.prerequisites.get()), daemon=False).start()

    def confirm_host(self, number, kind, fingerprint):
        response = {'event': threading.Event(), 'accepted': False}
        self.events.put(('trust', number, kind, fingerprint, response))
        while not response['event'].wait(.1):
            if self.cancel.is_set():
                return False
        return response['accepted']

    def worker(self, install, prerequisites):
        try:
            for number, connection in enumerate(self.connections, 1):
                if self.cancel.is_set():
                    break
                def emit(text, n=number):
                    self.events.put(('message', n, text))
                distributor = Distributor(ROOT, emit, lambda k, f, n=number: self.confirm_host(n, k, f), self.cancel)
                try:
                    distributor.run(connection, install=install, prerequisites=prerequisites)
                    self.events.put(('result', number, '安装通过' if install else '连接检查通过'))
                except Exception as error:
                    self.events.put(('result', number, '未完成'))
                    self.events.put(('message', number, str(error)))
        finally:
            for connection in self.connections:
                connection.forget()
            self.events.put(('finished',))

    def request_stop(self):
        self.cancel.set()
        self.status.configure(text='已请求停止；正在安装的设备会先完成或回滚。')

    def append(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', text+'\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def poll(self):
        try:
            while True:
                item = self.events.get_nowait()
                if item[0] == 'trust':
                    _, number, kind, fingerprint, response = item
                    response['accepted'] = messagebox.askyesno(
                        '仅本次连接信任主机', f'设备 #{number} 的 {kind} 指纹：\n\n{fingerprint}\n\n确认这是目标设备后，是否仅在本次连接中信任？不会保存到密钥文件。', parent=self.window)
                    response['event'].set()
                elif item[0] == 'message':
                    _, number, text = item
                    if text == 'INSTALLING':
                        self.installing = True
                        text = '上传完成，正在安装并进行运行检查…'
                    self.table.set(str(number), 'status', text[:70])
                    self.append(f'设备 #{number}：{text}')
                elif item[0] == 'result':
                    self.installing = False
                    self.table.set(str(item[1]), 'status', item[2])
                elif item[0] == 'finished':
                    self.running = False
                    self.installing = False
                    self.connections.clear()
                    self.password.configure(state='normal')
                    for entry in (self.username, self.port):
                        entry.configure(state='normal')
                    self.hosts.configure(state='normal')
                    for button in (self.check_button, self.install_button, self.clear_button):
                        button.configure(state='normal')
                    self.stop_button.configure(state='disabled')
                    self.status.configure(text='本次连接已关闭。填写内容仅在当前窗口内存中保留，可复用；清除或关闭后移除。')
                    if self.close_pending:
                        self.window.destroy()
                        return
        except queue.Empty:
            pass
        self.timer = self.window.after(100, self.poll)

    def close(self):
        if self.running:
            self.close_pending = True
            self.request_stop()
            return
        self.clear()
        self.window.destroy()


def connection_check():
    # Headless verification also avoids process arguments and saved credentials.
    connection = Connection(getpass.getpass('Target IP: '), getpass.getpass('Account: '), getpass.getpass('Password: '))
    def trust(kind, fingerprint):
        print(kind, fingerprint, flush=True)
        return getpass.getpass('Trust only this connection? [yes/no]: ') == 'yes'
    distributor = Distributor(ROOT, lambda text: print(text, flush=True), trust)
    distributor.run(connection, install=False)
    print('CONNECTION_CHECK_PASSED')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--connection-check', action='store_true')
    parser.add_argument('--verify-ui', action='store_true')
    args = parser.parse_args()
    if args.connection_check:
        connection_check()
        return
    window = tk.Tk()
    if args.verify_ui:
        window.withdraw()
    app = App(window)
    if args.verify_ui:
        window.update()
        assert not app.username.get() and not app.password.get() and not app.hosts.get('1.0', 'end').strip()
        app.hosts.insert('1.0', 'memory-only-test')
        app.username.insert(0, 'memory-only-test')
        app.password.insert(0, 'memory-only-test')
        app.clear()
        assert not app.username.get() and not app.password.get() and not app.hosts.get('1.0', 'end').strip()
        app.close()
        print('UI_CHECK_PASSED')
        return
    window.mainloop()


if __name__ == '__main__':
    main()
