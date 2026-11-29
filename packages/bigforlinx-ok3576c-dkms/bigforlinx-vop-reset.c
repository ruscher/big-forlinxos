// SPDX-License-Identifier: GPL-2.0-only
/*
 * bigforlinx_vop_reset - hand the RK3576 VOP2 over to the mainline driver in
 * reset state.
 *
 * The Forlinx vendor U-Boot (the anti-clone first stage that cannot be
 * replaced) always lights HDMI and the MIPI-DSI output for its logo and ignores
 * the device tree status of those nodes. Linux then inherits a VOP that is
 * scanning out the logo buffer; the mainline vop2 driver has no bootloader
 * handover and cannot recover it: endless POST_BUF_EMPTY underflow (no
 * picture), IOMMU "stall request timed out" and the shared IRQ disabled.
 *
 * This module pulses the VOP reset lines once, before rockchipdrm binds
 * (modprobe softdep), using the resets and clocks of the board DT node
 * compatible "bigforlinx,vop-reset". No register is touched directly.
 */
#include <linux/clk.h>
#include <linux/delay.h>
#include <linux/err.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/reset.h>

#define BF_MAX_CLKS 8

static int __init bf_vop_reset_init(void)
{
	struct clk *clks[BF_MAX_CLKS];
	struct reset_control *rst;
	struct device_node *np;
	int i, n = 0, ret = 0;

	np = of_find_compatible_node(NULL, NULL, "bigforlinx,vop-reset");
	if (!np) {
		pr_info("bigforlinx-vop-reset: no bigforlinx,vop-reset node, nothing to do\n");
		return 0;
	}

	rst = of_reset_control_array_get_exclusive(np);
	if (IS_ERR(rst)) {
		ret = PTR_ERR(rst);
		pr_err("bigforlinx-vop-reset: cannot get the reset lines: %d\n", ret);
		goto out_node;
	}

	/* the resets are synchronous: keep the VOP clocks running meanwhile */
	for (i = 0; i < BF_MAX_CLKS; i++) {
		struct clk *c = of_clk_get(np, i);

		if (IS_ERR(c))
			break;
		if (clk_prepare_enable(c)) {
			clk_put(c);
			continue;
		}
		clks[n++] = c;
	}

	ret = reset_control_assert(rst);
	if (!ret) {
		udelay(20);
		ret = reset_control_deassert(rst);
	}
	if (ret)
		pr_err("bigforlinx-vop-reset: reset failed: %d\n", ret);
	else
		pr_info("bigforlinx-vop-reset: VOP reset before the display driver (%d clocks held)\n", n);

	while (n--) {
		clk_disable_unprepare(clks[n]);
		clk_put(clks[n]);
	}
	reset_control_put(rst);
out_node:
	of_node_put(np);
	/* stay loaded: the work is done, failing would only make modprobe noisy */
	return 0;
}

static void __exit bf_vop_reset_exit(void)
{
}

module_init(bf_vop_reset_init);
module_exit(bf_vop_reset_exit);

MODULE_DESCRIPTION("Big ForlinxOS: reset the RK3576 VOP left running by the vendor bootloader");
MODULE_LICENSE("GPL");
