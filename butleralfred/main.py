from utils import *

def main():
	item = ItemStore("profiles")
	for i in range(100):
		proxy(item.ip)
		run_module("setup_wallet")
		item.save()
		unproxy()
