// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import "@reactive/src/interfaces/ISystemContract.sol";

/// @notice Test double for the Reactive system contract, etched at 0x8888...8888.
/// @dev Records subscriptions and callback requests instead of executing them.
contract MockSystem is ISystemContract {
    uint256 public subscribeCalls;
    uint256 public callbackRequests;
    uint256 public lastChainId;
    address public lastRecipient;
    uint64 public lastGasLimit;
    bytes public lastPayload;

    receive() external payable {}

    function debt(address) external pure returns (uint256) {
        return 0;
    }

    function subscribe(uint256, address, uint256, uint256, uint256, uint256) external {
        subscribeCalls += 1;
    }

    function unsubscribe(uint256, address, uint256, uint256, uint256, uint256) external {}

    function requestCallback(CallbackVersion, bytes memory) external {}

    function requestCallbackV_1_0(CallbackConfiguration_V_1_0 memory config_) external {
        callbackRequests += 1;
        lastChainId = config_.chainId;
        lastRecipient = config_.recipient;
        lastGasLimit = config_.gasLimit;
        lastPayload = config_.payload;
    }
}

/// @notice Test double for a destination-chain callback proxy.
contract MockProxy is IPayable {
    receive() external payable {}

    function debt(address) external pure returns (uint256) {
        return 0;
    }
}
