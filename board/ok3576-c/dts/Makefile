# Build the Big ForlinxOS board DTB against a mainline kernel tree.
#   make LINUX=/path/to/linux   (only arch/arm64/boot/dts/rockchip and include/ are needed)
LINUX ?= $(error set LINUX=/path/to/linux-source)
DTC   ?= dtc
CPP   ?= cpp
OUT   ?= out
DTS    = rk3576-forlinx-ok3576-c.dts
DTB    = $(OUT)/$(DTS:.dts=.dtb)

all: $(DTB)

$(OUT):
	mkdir -p $@

$(DTB): $(DTS) | $(OUT)
	$(CPP) -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
	  -I $(LINUX)/arch/arm64/boot/dts/rockchip -I $(LINUX)/include \
	  -I $(LINUX)/scripts/dtc/include-prefixes $< -o $(OUT)/$(DTS).pp
	$(DTC) -@ -I dts -O dtb -W no-unit_address_vs_reg -o $@ $(OUT)/$(DTS).pp

check: $(DTB)
	$(DTC) -I dtb -O dts -q $(DTB) >/dev/null && echo "DTB OK: $(DTB)"

clean:
	rm -rf $(OUT)

.PHONY: all check clean
